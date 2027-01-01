import asyncio
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from pixelle_video.services.llm_providers.compatibility import Compatibility
from unittest.mock import AsyncMock, patch

from streamlit.testing.v1 import AppTest

from pixelle_video.config import config_manager
from pixelle_video.config.schema import LLMConfig, PixelleVideoConfig
from pixelle_video.services.llm_providers import antigravity as agy, provider_scope, resolve_provider
from pixelle_video.services.llm_service import LLMService
from pixelle_video.utils.content_generators import generate_narrations_from_topic


class Capture(io.BytesIO):
    def close(self):
        self.payload = self.getvalue()
        super().close()


class AntigravityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        cfg = PixelleVideoConfig(llm={"provider": "antigravity", "antigravity_timeout_s": 75})
        self.enterContext(patch.object(config_manager, "config", cfg))
        self.enterContext(patch.object(agy, "executable", return_value="agy.exe"))
        self.enterContext(patch.object(agy, "check_cli", new_callable=AsyncMock))
        self.cli = self.enterContext(patch.object(agy, "run_cli", side_effect=self.fake))
        self.forbidden = [self.enterContext(patch("pixelle_video.services.llm_providers." + name,
                                                  side_effect=AssertionError))
                          for name in ("openai_compatible.AsyncOpenAI", "copilot.run_cli", "codex.run_cli")]
        self.llm = LLMService({})
        self.mode = "strict"
        self.steps = []
        self.login = 0
        self.result = {"status": "SUCCESS", "response": "OK", "usage": {"total_tokens": 14}}
        self.writer = Capture()
        self.root = None

    def tearDown(self):
        for forbidden in self.forbidden:
            forbidden.assert_not_called()
        if self.root:
            self.assertFalse(self.root.exists())

    async def fake(self, argv, data, cwd, timeout, **kwargs):
        self.root = Path(cwd)
        if "login" in argv:
            self.assertEqual(argv[1:], ["login", "--status"])
            return self.login, b"", b""
        self.assertEqual(timeout, 75)
        self.assertEqual(data, b"")
        self.assertNotIn("--dangerously-skip-permissions", argv)
        self.assertIn("--no-server", argv)
        self.assertIn("--disable-slash-commands", argv)
        self.assertFalse(kwargs.get("image_exec"))
        settings = json.loads(argv[argv.index("--settings") + 1])
        self.assertEqual(settings["toolPermission"], "strict")
        self.assertEqual(set(settings["permissions"]["deny"]), {
            "read_file(*)", "write_file(*)", "command(*)", "unsandboxed(*)",
            "mcp(*)", "read_url(*)", "execute_url(*)"})
        init = {"cwd": cwd, "permission_mode": self.mode}
        if "--model" in argv:
            init["model"] = argv[argv.index("--model")+1]
        if "--json-schema" in argv:
            init["json_schema"] = json.loads(Path(argv[argv.index("--json-schema")+1]).read_text("utf8"))
        events = [{"event": "init", "init": init}, *self.steps, {"event": "result", "result": self.result}]
        reader = io.BytesIO(b"".join(json.dumps(e).encode() + b"\n" for e in events))
        return kwargs["protocol"](self.writer, reader)

    async def test_unicode_single_message_and_model(self):
        prompt = "Xin chào\n/command $(echo hi) 🎬"
        self.assertEqual(await self.llm(prompt, model="gemini-helium-low"), "OK")
        self.assertEqual(len(self.writer.payload.splitlines()), 1)
        self.assertEqual(json.loads(self.writer.payload)["message"]["content"], prompt)
        argv = self.cli.await_args.args[0]
        self.assertNotIn(prompt, str(argv))
        self.assertIn("gemini-helium-low", argv)
        self.assertEqual(self.llm.token_usage["antigravity", "total_tokens"], 14)

    async def test_three_scenes(self):
        self.result["structured_output"] = {"narrations": ["A", "B", "C"]}
        self.assertEqual(await generate_narrations_from_topic(self.llm, "AI", 3), ["A", "B", "C"])
        self.assertEqual(self.llm.invocations, {"antigravity": 1})

    async def test_schema_finish_with_internal_turns(self):
        self.steps = [{"event": "step_update", "step_update": {"step_type": kind}}
                      for kind in ("user_input", "agent_response", "finish")]
        self.result.update(num_turns=2, structured_output={"narrations": ["A", "B", "C"]})
        self.assertEqual(await generate_narrations_from_topic(self.llm, "AI", 3), ["A", "B", "C"])
        self.assertEqual(len(self.writer.payload.splitlines()), 1)
        self.assertEqual(self.cli.await_count, 2)

    async def test_second_result_is_rejected(self):
        self.steps.append({"event": "result", "result": self.result})
        with self.assertRaises(agy.InvalidResponse):
            await self.llm("hello")

    async def test_invalid_scene(self):
        self.result["structured_output"] = {"narrations": ["A", " ", "C"]}
        with self.assertRaises(agy.InvalidResponse):
            await generate_narrations_from_topic(self.llm, "AI", 3)

    async def test_missing_schema_output(self):
        with self.assertRaises(agy.InvalidResponse):
            await generate_narrations_from_topic(self.llm, "AI", 3)

    async def test_unsafe_init_stops_before_prompt(self):
        self.mode = "always-proceed"
        with self.assertRaises(agy.UnsupportedCapability):
            await self.llm("sensitive")
        self.assertEqual(self.writer.getvalue(), b"")

    async def test_tool_attempt(self):
        self.steps.append({"event": "step_update", "step_update": {"step_type": "tool"}})
        with self.assertRaises(agy.UnsupportedCapability):
            await self.llm("hi")

    async def test_auth_failure_no_prompt(self):
        self.login = 1
        with self.assertRaises(agy.AuthenticationError):
            await self.llm("hi")
        self.assertEqual(self.cli.await_count, 1)

    async def test_quota_no_retry(self):
        self.result = {"status": "ERROR", "error": "quota exceeded"}
        with self.assertRaises(agy.QuotaExceeded):
            await self.llm("hi")
        self.assertEqual(self.cli.await_count, 2)

    async def test_timeout_and_cancel(self):
        for error in (agy.ProviderTimeout, asyncio.CancelledError):
            with patch.object(agy, "_check", new_callable=AsyncMock):
                self.cli.side_effect = error
                with self.assertRaises(error):
                    await self.llm("hi")
                self.assertFalse(Path(self.cli.await_args.args[2]).exists())

    async def test_probe(self):
        self.result["response"] = "ANTIGRAVITY_OK"
        self.assertTrue((await self.llm.probe()).available)
        self.assertEqual(self.cli.await_count, 2)

    async def test_switching(self):
        with provider_scope() as cfg:
            self.assertIsInstance(resolve_provider(cfg), agy.AntigravityProvider)
            config_manager.config.llm.provider = "copilot"
            self.assertEqual(await self.llm("hi"), "OK")
        self.assertEqual(config_manager.config.llm.provider, "copilot")

    async def test_reject_overrides(self):
        for opts in ({"model": "--mode"}, {"api_key": "unused"}, {"images": []}):
            with self.assertRaises(agy.UnsupportedCapability):
                await self.llm("hi", **opts)
        self.cli.assert_not_awaited()


class SettingsTests(unittest.TestCase):
    def test_switch_preserves_empty_media_settings(self):
        with patch.object(config_manager, "config", PixelleVideoConfig()):
            before = config_manager.config.api_providers.model_dump()
            config_manager.set_antigravity_config()
            self.assertEqual(config_manager.config.api_providers.model_dump(), before)

    def test_missing_executable_and_invalid_config(self):
        with patch.dict(os.environ, {"LOCALAPPDATA": ""}), self.assertRaises(agy.Unavailable):
            agy.executable()
        with self.assertRaises(ValueError):
            LLMConfig(provider="antigravity", antigravity_timeout_s=0)

    def test_persist_without_inference(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.object(config_manager, "config_path", Path(tmp)/"config.yaml"),
              patch.object(config_manager, "config", PixelleVideoConfig()),
              patch.object(agy, "check_login", new_callable=AsyncMock),
              patch.object(agy, "run_cli", new_callable=AsyncMock) as cli):
            # Save All populates blank endpoints with the UI's existing defaults.
            # Check that actual configured endpoints survive switching providers.
            for name in ("openai", "ark", "dashscope", "kling"):
                config_manager.set_api_provider_config(name, {"base_url": f"https://{name}.invalid/v1"})
            media = config_manager.config.api_providers.model_dump()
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
            app.selectbox(key="llm_provider").select("antigravity").run(timeout=20)
            self.assertFalse(any((i.key or "").startswith("llm_api_key") for i in app.text_input))
            app.text_input(key="antigravity_model_input").set_value("gemini-helium-low")
            app.number_input(key="antigravity_timeout_input").set_value(76)
            app.button(key="save_config_btn").click().run(timeout=20)
            self.assertFalse(app.exception)
            config_manager.reload()
            self.assertTrue(config_manager.validate())
            self.assertEqual(config_manager.config.llm.provider, "antigravity")
            self.assertEqual(config_manager.config.llm.active_model, "gemini-helium-low")
            self.assertEqual(config_manager.config.llm.antigravity_timeout_s, 76)
            self.assertEqual(config_manager.config.api_providers.model_dump(), media)
            cli.assert_not_awaited()
