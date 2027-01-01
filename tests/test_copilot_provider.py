import asyncio
import json
from pathlib import Path
from pixelle_video.services.llm_providers.compatibility import Compatibility
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from streamlit.testing.v1 import AppTest

from pixelle_video.config import config_manager
from pixelle_video.config.schema import LLMConfig, PixelleVideoConfig
from pixelle_video.services.api_media import APIProviderMediaService
from pixelle_video.services.llm_providers import resolve_provider
from pixelle_video.services.llm_providers import copilot
from pixelle_video.services.llm_providers.base import (
    AuthenticationError,
    InvalidResponse,
    LLMRequest,
    ProviderTimeout,
    QuotaExceeded,
    Unavailable,
    UnsupportedCapability,
)
from pixelle_video.services.llm_service import LLMService


class TestCopilotProvider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.config = PixelleVideoConfig(llm={
            "provider": "copilot",
            "copilot_model": "claude-haiku-4.5",
            "copilot_timeout_s": 45,
        })
        self.enterContext(patch.object(config_manager, "config", self.config))
        self.enterContext(patch.object(copilot, "executable", return_value=r"C:\Copilot\copilot.exe"))
        self.enterContext(patch.object(copilot, "check_cli", new_callable=AsyncMock))
        self.cli = self.enterContext(patch.object(copilot, "run_cli", AsyncMock(return_value=(0, b"answer", b""))))
        self.client = self.enterContext(
            patch("pixelle_video.services.llm_providers.openai_compatible.AsyncOpenAI")
        )
        self.codex_cli = self.enterContext(
            patch("pixelle_video.services.llm_providers.codex.run_cli", new_callable=AsyncMock)
        )
        self.llm = LLMService({})

    def tearDown(self):
        self.client.assert_not_called()
        self.codex_cli.assert_not_awaited()

    def request(self, prompt="hello", model="", schema=None, options=None):
        return LLMRequest(prompt, model, 0.7, 2000, schema, options or {})

    async def test_registration_routing_and_isolated_unicode_input(self):
        self.assertIsInstance(resolve_provider(self.config.llm), copilot.CopilotProvider)
        prompt = "Chào Việt Nam! 😊 中文\n$(Write-Host hacked)"
        self.cli.return_value = (0, "Final answer".encode("utf-8"), b"progress and usage are separate")

        self.assertEqual(await self.llm(prompt), "Final answer")

        argv, data, cwd, timeout = self.cli.await_args.args
        self.assertEqual(data, prompt.encode("utf-8"))
        self.assertNotIn(prompt, " ".join(argv))
        self.assertEqual(timeout, 45)
        self.assertIn("--available-tools=__none__", argv)
        self.assertIn("--deny-tool=read", argv)
        self.assertIn("--deny-tool=write", argv)
        self.assertIn("--deny-tool=shell", argv)
        self.assertIn("--no-custom-instructions", argv)
        self.assertIn("--disable-builtin-mcps", argv)
        self.assertIn("--no-auto-update", argv)
        self.assertIn("--silent", argv)
        self.assertEqual(argv[argv.index("--output-format") + 1], "text")
        self.assertEqual(argv[argv.index("--model") + 1], "claude-haiku-4.5")
        self.assertNotIn("--allow-all-tools", argv)
        self.assertNotIn("--prompt", argv)
        self.assertNotIn("-p", argv)
        for permission in ("url", "memory", "MCP-SERVER"):
            self.assertIn("--deny-tool=" + permission, argv)
        self.assertFalse(Path(cwd).exists())
        self.assertEqual(self.llm.active, "claude-haiku-4.5")

    async def test_usage_file_and_structured_json_response(self):
        schema = {
            "type": "object",
            "properties": {
                "narrations": {
                    "type": "array", "items": {"type": "string"},
                    "minItems": 3, "maxItems": 3,
                },
            },
            "required": ["narrations"],
        }
        response = json.dumps({"narrations": ["One", "Two", "Three"]}, ensure_ascii=False)

        async def cli(argv, data, cwd, timeout):
            usage_path = Path(argv[argv.index("--usage-output-file") + 1])
            usage_path.write_text(json.dumps({"totalNanoAiu": 2_000_000_000}), encoding="utf-8")
            return 0, response.encode("utf-8"), b""

        self.cli.side_effect = cli
        result = await self.llm("Generate three English narrations", json_schema=schema)
        self.assertEqual(json.loads(result), {"narrations": ["One", "Two", "Three"]})
        self.assertEqual(self.llm.token_usage["copilot", "total_nano_aiu"], 2_000_000_000)
        argv, data, _, _ = self.cli.await_args.args
        self.assertIn(b'"minItems":3', data)
        self.assertEqual(argv[argv.index("--usage-output-file") + 1].split("\\")[-1], "usage.json")

    async def test_invalid_structured_response_is_not_retried(self):
        self.cli.return_value = (0, b'{"wrong":[]}', b"")
        with self.assertRaises(InvalidResponse):
            await self.llm(
                "Generate narrations",
                json_schema={
                    "type": "object", "properties": {
                        "narrations": {"type": "array", "minItems": 1, "maxItems": 1},
                    },
                },
            )
        self.cli.assert_awaited_once()

    async def test_authentication_quota_timeout_and_cancellation_errors(self):
        for diagnostic, error in (
            (b"Authentication required: run copilot login", AuthenticationError),
            (b"Copilot premium request quota exceeded", QuotaExceeded),
        ):
            self.cli.reset_mock()
            self.cli.return_value = (1, b"", diagnostic)
            with self.assertRaises(error):
                await copilot.CopilotProvider(self.config.llm).generate(self.request())
            self.cli.assert_awaited_once()

        self.cli.reset_mock()
        self.cli.side_effect = ProviderTimeout("deadline")
        with self.assertRaisesRegex(ProviderTimeout, "GitHub Copilot CLI timed out"):
            await copilot.CopilotProvider(self.config.llm).generate(self.request())

        self.cli.reset_mock()
        self.cli.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await copilot.CopilotProvider(self.config.llm).generate(self.request())

    async def test_windows_process_quota_is_not_copilot_usage(self):
        self.cli.return_value = (1, b"", b"[WinError 1816] Not enough quota is available to process this command")
        with self.assertRaisesRegex(Unavailable, "1816"):
            await self.llm("test")
        self.cli.assert_awaited_once()

    async def test_missing_cli_and_unsupported_capabilities(self):
        with patch.object(copilot, "executable", side_effect=Unavailable("missing")):
            with self.assertRaises(Unavailable):
                await copilot.CopilotProvider(self.config.llm).generate(self.request())
        self.cli.assert_not_awaited()

        provider = copilot.CopilotProvider(self.config.llm)
        with self.assertRaises(UnsupportedCapability):
            await provider.generate(self.request(options={"api_key": "not-used"}))
        with self.assertRaises(UnsupportedCapability):
            await provider.generate(self.request(model="--help"))
        self.cli.assert_not_awaited()

    async def test_media_text_error_does_not_fall_back(self):
        self.cli.return_value = (1, b"", b"Authentication required")
        service = APIProviderMediaService({}, core=type("Core", (), {"llm": self.llm})())
        with self.assertRaises(AuthenticationError):
            await service._neutralize_video_prompt("a video prompt")
        self.cli.assert_awaited_once()

    async def test_explicit_probe_uses_single_request(self):
        self.cli.return_value = (0, b"COPILOT_OK", b"")
        result = await copilot.CopilotProvider(self.config.llm).probe()
        self.assertTrue(result.available)
        self.cli.assert_awaited_once()

    def test_configuration_validation_and_persistence(self):
        with self.assertRaises(ValueError):
            LLMConfig(provider="unknown")
        with self.assertRaises(ValueError):
            LLMConfig(provider="copilot", copilot_timeout_s=2)

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(config_manager, "config_path", Path(folder) / "config.yaml"),
            patch.object(config_manager, "config", PixelleVideoConfig()),
        ):
            config_manager.set_copilot_config("claude-haiku-4.5", 91)
            config_manager.save()
            config_manager.reload()
            self.assertTrue(config_manager.validate())
            self.assertEqual(config_manager.config.llm.provider, "copilot")
            self.assertEqual(config_manager.config.llm.copilot_model, "claude-haiku-4.5")
            self.assertEqual(config_manager.config.llm.copilot_timeout_s, 91)


class TestCopilotSettings(unittest.TestCase):
    def test_ui_persists_provider_without_passive_inference(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(config_manager, "config_path", Path(folder) / "config.yaml"),
            patch.object(config_manager, "config", PixelleVideoConfig()),
            patch.object(copilot, "executable", return_value=r"C:\Copilot\copilot.exe"),
            patch.object(copilot, "run_cli", new_callable=AsyncMock) as cli,
        ):
            self.enterContext(patch("web.components.cli_status._status", return_value=Compatibility("1.2.3", False)))
            app = AppTest.from_string("""
from unittest.mock import patch
import streamlit as st
from web.components.settings import render_advanced_settings
original = st.get_option
with patch.object(st, "get_option", lambda k: "127.0.0.1" if k == "server.address" else original(k)):
    render_advanced_settings()
""")
            app.run(timeout=30)
            self.assertFalse(app.exception)
            app.selectbox(key="llm_provider").select("copilot").run()
            self.assertFalse(app.exception)
            self.assertTrue(any(item.key == "copilot_model_input" for item in app.text_input))
            self.assertTrue(any(item.key == "copilot_timeout_input" for item in app.number_input))
            self.assertFalse(any((item.key or "").startswith("llm_api_key") for item in app.text_input))
            cli.assert_not_awaited()

            app.text_input(key="copilot_model_input").set_value("claude-haiku-4.5").run()
            app.number_input(key="copilot_timeout_input").set_value(91).run()
            app.button(key="save_config_btn").click().run()
            self.assertFalse(app.exception)
            config_manager.reload()
            self.assertEqual(config_manager.config.llm.provider, "copilot")
            self.assertEqual(config_manager.config.llm.copilot_model, "claude-haiku-4.5")
            self.assertEqual(config_manager.config.llm.copilot_timeout_s, 91)
            self.assertTrue(config_manager.validate())
            cli.assert_not_awaited()
