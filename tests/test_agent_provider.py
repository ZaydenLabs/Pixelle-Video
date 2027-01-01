"""Offline tests only. Never launch Codex or contact a model service."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import ClientResponseError
from api.routers.llm import llm_chat
from api.dependencies import request_core
from fastapi import HTTPException
from api.schemas.llm import LLMChatRequest
from pixelle_video.config import config_manager
from pixelle_video.config.schema import LLMConfig, PixelleVideoConfig
from pixelle_video.services.llm_service import LLMService
from pixelle_video.services.llm_providers import codex, provider_scope
from pixelle_video.services.llm_providers.base import (
    AuthenticationError, InvalidResponse, ProviderTimeout, QuotaExceeded,
    ProviderError, Unavailable, UnsupportedCapability,
)
from pixelle_video.services.llm_providers.cli_runner import run_cli
from pixelle_video.services.api_media import APIProviderMediaService
from pixelle_video.services.frame_html import HTMLFrameGenerator
from pixelle_video.services.image_job import ImageJob
from pixelle_video.pipelines.asset_based import AssetBasedPipeline
from pixelle_video.pipelines.custom import CustomPipeline
from pixelle_video.utils import content_generators as cg
from pixelle_video.utils import tts_util
from web.pipelines.digital_human import _promotion_copy


def events(text):
    rows = [{"type": "thread.started"}, {"type": "turn.started"},
            {"type": "item.completed", "item": {"type": "agent_message", "text": text}},
            {"type": "turn.completed", "usage": {"input_tokens": 234, "output_tokens": 35}}]
    return 0, "\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode(), b"diagnostic"


class TestAgent(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(config_manager, "config", PixelleVideoConfig(llm={"provider": "codex"})))
        self.llm = LLMService({})
        self.core = SimpleNamespace(llm=self.llm, media=None, video=None, tts=None)
        self.enterContext(patch.object(codex, "executable", return_value="codex.exe"))
        self.enterContext(patch.object(codex.CodexProvider, "_check", AsyncMock()))
        self.cli = self.enterContext(patch.object(codex, "run_cli", AsyncMock(return_value=events("OK"))))
        self.client = self.enterContext(patch("pixelle_video.services.llm_providers.openai_compatible.AsyncOpenAI"))
        self.discovery = self.enterContext(patch("pixelle_video.utils.llm_util.fetch_available_models"))

    def tearDown(self):
        self.client.assert_not_called()
        self.discovery.assert_not_called()

    async def test_text_a1_to_a6(self):
        self.assertEqual(await cg.generate_title(self.llm, "title", strategy="llm"), "OK")
        self.assertEqual(await CustomPipeline(self.core)._custom_prompt_generation("hello"), "OK")
        for title in ("A3", "A4"):
            self.assertEqual(await _promotion_copy(self.core, title), "OK")
        self.assertEqual(await APIProviderMediaService({}, self.core)._neutralize_video_prompt("test"), "OK")
        self.assertEqual((await llm_chat(LLMChatRequest(prompt="test"), self.core)).content, "OK")
        self.assertEqual(self.cli.await_count, 6)

    async def test_unicode_and_scope(self):
        prompt = "Chào Việt Nam! 😊 中文\n$(echo hello)"
        self.cli.return_value = events(prompt)
        with provider_scope():
            config_manager.set_llm_config("unused", "https://invalid.invalid", "fake")
            self.assertEqual(await self.llm(prompt), prompt)
        argv, data, cwd, timeout = self.cli.await_args.args
        self.assertIn(prompt.encode(), data)
        self.assertNotIn(prompt, " ".join(argv))
        self.assertIn("--ephemeral", argv)
        self.assertIn("shell_tool", argv)
        self.assertFalse(Path(cwd).exists())
        self.assertEqual(self.llm.token_usage["codex", "input_tokens"], 234)

    async def test_b1_to_b4(self):
        for fn in (cg.generate_narrations_from_topic, cg.generate_narrations_from_content):
            self.cli.return_value = events(json.dumps({"narrations": ["Scene"] * 10}))
            self.assertEqual(len(await fn(self.llm, "topic", 10)), 10)
        for fn, key in [(cg.generate_image_prompts, "image_prompts"), (cg.generate_video_prompts, "video_prompts")]:
            self.cli.side_effect = [events(json.dumps({key: ["image"] * n})) for n in (10, 1)]
            self.assertEqual(len(await fn(self.llm, ["line"] * 11)), 11)
        self.assertEqual(self.cli.await_count, 6)
        self.assertIn("--output-schema", self.cli.await_args.args[0])

    async def test_b5(self):
        pipeline = AssetBasedPipeline(self.core)
        pipeline.asset_index = {"private.jpg": {"description": "book"}}
        ctx = SimpleNamespace(request={}, input_text="intent", title="title")
        scene = dict(scene_number=1, narrations=["Hello"], asset_path="asset_1", duration=4)
        self.cli.return_value = events(json.dumps({"scenes": [scene]}))
        await pipeline.generate_content(ctx)
        self.assertEqual(ctx.script[0]["asset_path"], "private.jpg")
        self.assertNotIn(b"private.jpg", self.cli.await_args.args[1])
        for bad in ([scene, scene], [dict(scene, duration=-2)], [dict(scene, asset_path="x")],
                    [dict(scene, narrations=[" "])], [dict(scene, scene_number="1")],
                    [dict(scene, duration="4")], []):
            self.cli.return_value = events(json.dumps({"scenes": bad}))
            with self.assertRaises((ValueError, InvalidResponse)):
                await pipeline.generate_content(ctx)

    async def test_bad_json(self):
        for text in ["oops", "{}", '{"narrations":"hello"}', '{"narrations":[""]}',
                     '{"narrations":[5]}', '{"narrations":["one","two"]}']:
            self.cli.return_value = events(text)
            with self.assertRaises(InvalidResponse):
                await cg.generate_narrations_from_topic(self.llm, "topic", 1)

    def test_progress_and_final(self):
        for tag in ("todo_list", "error", "reasoning", "agent_message", "command_execution", "unknown"):
            item = {"type": tag, "phase": "commentary", "text": "progress"}
            progress = json.dumps({"type": "item.completed", "item": item}).encode() + b"\n"
            raw = progress + events("answer")[1]
            if tag in ("command_execution", "unknown"):
                with self.assertRaises(UnsupportedCapability):
                    codex.parse_result(0, raw, b"")
            else:
                self.assertEqual(codex.parse_result(0, raw, b"", "answer").text, "answer")
        with self.assertRaises(InvalidResponse):
            codex.parse_result(*events("answer"), final="other")

    async def test_errors_no_retry(self):
        for result, error in [((1, b"", b"401"), AuthenticationError), ((1, b"", b"quota"), QuotaExceeded),
                              ((0, b"extra\n" + events("a")[1], b""), InvalidResponse),
                              ((0, b"", b""), InvalidResponse)]:
            self.cli.reset_mock()
            self.cli.return_value = result
            with self.assertRaises(error):
                await cg.generate_video_prompts(self.llm, ["one"])
            self.cli.assert_awaited_once()
            with self.assertRaises(error):
                await APIProviderMediaService({}, self.core)._neutralize_video_prompt("x")

    async def test_unsupported_missing(self):
        for opts in ({"images": ["file"]}, {"stream": True}, {"api_key": "x"}, {"base_url": "x"}):
            with self.assertRaises(UnsupportedCapability):
                await self.llm("a", **opts)
        codex.executable.side_effect = Unavailable("missing")
        with self.assertRaises(Unavailable):
            await self.llm("a")
        self.cli.assert_not_called()

    async def test_rest_errors(self):
        with self.assertRaises(HTTPException) as unsupported:
            await llm_chat(LLMChatRequest(prompt="test", temperature=1), self.core)
        self.assertEqual(unsupported.exception.status_code, 422)
        self.cli.assert_not_called()
        self.cli.return_value = (1, b"", b"quota")
        with self.assertRaises(HTTPException) as quota:
            await llm_chat(LLMChatRequest(prompt="test"), self.core)
        self.assertEqual(quota.exception.status_code, 429)

    async def test_reject_remote_agent(self):
        request = SimpleNamespace(client=SimpleNamespace(host="192.0.2.15"), headers={})
        with self.assertRaises(HTTPException) as err:
            await anext(request_core(request))
        self.assertEqual(err.exception.status_code, 403)
        self.cli.assert_not_called()

    async def test_invalid_agent_configuration(self):
        with self.assertRaises(ValueError):
            LLMConfig(provider="unknown")
        with self.assertRaises(ValueError):
            LLMConfig(provider="codex", agent_model="--help")
        with self.assertRaises(ValueError):
            LLMConfig(provider="codex", timeout_s=-1)

    async def test_submit_snapshot(self):
        with provider_scope():
            task = asyncio.create_task(self.llm("test"))
        config_manager.set_llm_config("unused", "https://invalid.invalid", "other")
        self.assertEqual(await task, "OK")
        self.cli.assert_awaited_once()

    async def test_persistence_and_api(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(config_manager, "config_path", Path(folder)/"config.yaml"):
            config_manager.set_agent_config("test-model", 250)
            config_manager.save()
            config_manager.reload()
            self.assertTrue(config_manager.validate())
            self.assertEqual(config_manager.config.llm, LLMConfig(provider="codex", agent_model="test-model", timeout_s=250))
        config_manager.config = PixelleVideoConfig(llm={"model": "local", "api_key": "ollama",
                                                       "base_url": "http://localhost:11434/v1"})
        client = self.client.return_value.__aenter__.return_value
        client.chat.completions.create = AsyncMock(return_value=Mock(choices=[Mock(message=Mock(content="text"))]))
        self.assertEqual(await self.llm("hello"), "text")
        self.client.assert_called_once_with(base_url="http://localhost:11434/v1", api_key="ollama")
        self.client.reset_mock()
        self.cli.assert_not_called()

    def test_markup(self):
        renderer = HTMLFrameGenerator("templates/1080x1920/static_default.html")
        self.assertEqual(renderer._replace_parameters("{{text}}", {"text": "<script>"}), "&lt;script&gt;")

    async def test_valid_api_asset_script_uses_asset_ids(self):
        config_manager.config = PixelleVideoConfig(llm={
            "provider": "api", "api_key": "test", "base_url": "https://example.invalid/v1", "model": "test"
        })
        response = json.dumps({"scenes": [{
            "scene_number": "1", "asset_path": "asset_1",
            "narrations": ["A clear narration"], "duration": "4"
        }]})
        client = self.client.return_value.__aenter__.return_value
        client.chat.completions.create = AsyncMock(
            return_value=Mock(choices=[Mock(message=Mock(content=response))])
        )
        pipeline = AssetBasedPipeline(self.core)
        pipeline.asset_index = {"private/local.jpg": {"description": "A city street"}}
        context = SimpleNamespace(request={}, input_text="A city", title="")

        await pipeline.generate_content(context)

        self.assertEqual(context.script[0]["asset_path"], "private/local.jpg")
        self.assertEqual((context.script[0]["scene_number"], context.script[0]["duration"]), (1, 4))
        prompt = client.chat.completions.create.await_args.kwargs["messages"][0]["content"]
        self.assertIn("asset_1", prompt)
        self.assertNotIn("private/local.jpg", prompt)
        self.client.reset_mock()

    async def test_api_video_prompt_retries_provider_errors(self):
        config_manager.config = PixelleVideoConfig(llm={"provider": "api"})
        llm = AsyncMock(side_effect=[
            ProviderError("temporary API error"),
            json.dumps({"video_prompts": ["A compatible video prompt"]}),
        ])

        self.assertEqual(await cg.generate_video_prompts(llm, ["Narration"]), ["A compatible video prompt"])
        self.assertEqual(llm.await_count, 2)

    async def _generate_video_with_config(self, provider, params, failures):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "video.mp4"
            attempts = 0

            def generate_video(**kwargs):
                nonlocal attempts
                attempts += 1
                if attempts <= failures:
                    raise RuntimeError("content inspection rejected")
                Path(kwargs["save_path"]).write_bytes(b"video")

            client = Mock()
            client.generate_video.side_effect = generate_video
            service = APIProviderMediaService({})
            rewrite = AsyncMock(return_value="neutral prompt")
            with (
                patch("pixelle_video.services.llm_providers.current_config",
                      return_value=SimpleNamespace(provider=provider)),
                patch.object(service, "_video_capabilities", return_value={}),
                patch.object(service, "_create_video_client", return_value=client),
                patch.object(service, "_ratio", return_value="16:9"),
                patch.object(service, "_video_duration", return_value=5),
                patch.object(service, "_video_resolution", return_value="720p"),
                patch.object(service, "_video_options", return_value={}),
                patch.object(service, "_is_content_inspection_error", return_value=True),
                patch.object(service, "_neutralize_video_prompt", new=rewrite),
            ):
                await service._generate_video(
                    provider="dashscope", model="test", prompt="original prompt", image_path="first.png",
                    output_path=str(output), duration=5, width=1920, height=1080, **params
                )
            return attempts, rewrite.await_count

    async def test_commercial_video_retry_default_is_independent_of_text_provider(self):
        for provider in ("api", "codex", "copilot"):
            attempts, rewrites = await self._generate_video_with_config(provider, {}, failures=1)
            self.assertEqual((attempts, rewrites), (2, 1))

    async def test_explicit_commercial_video_retry_count_is_preserved(self):
        attempts, rewrites = await self._generate_video_with_config(
            "codex", {"prompt_safety_retries": 2}, failures=2
        )
        self.assertEqual((attempts, rewrites), (3, 2))

    async def test_edge_tts_retries_http_auth_and_rate_limit_errors(self):
        class FakeCommunicate:
            def __init__(self, error=None):
                self.error = error

            async def stream(self):
                if self.error:
                    raise self.error
                yield {"type": "audio", "data": b"speech"}

        for status in (401, 403, 429):
            error = ClientResponseError(request_info=Mock(), history=(), status=status)
            with (
                patch.object(tts_util, "_USE_CERTIFI_SSL", False),
                patch.object(tts_util.edge_tts_sdk, "Communicate",
                             side_effect=[FakeCommunicate(error), FakeCommunicate()]) as communicate,
                patch.object(tts_util.asyncio, "sleep", new_callable=AsyncMock),
            ):
                self.assertEqual(await tts_util.edge_tts("hello", retry_count=1), b"speech")
                self.assertEqual(communicate.call_count, 2)

            with (
                patch.object(tts_util, "_USE_CERTIFI_SSL", False),
                patch.object(tts_util.edge_tts_sdk, "Communicate",
                             side_effect=[FakeCommunicate(error), FakeCommunicate(error)]) as communicate,
                patch.object(tts_util.asyncio, "sleep", new_callable=AsyncMock),
            ):
                with self.assertRaises(ClientResponseError):
                    await tts_util.edge_tts("hello", retry_count=1)
                self.assertEqual(communicate.call_count, 2)

    async def test_default_template_and_optional_custom_assets(self):
        source = "templates/1080x1920/static_default.html"
        upstream_background = "https://img.alicdn.com/imgextra/i2/O1CN01TngrfY1NTZK1xwuWd_!!6000000001571-0-tps-690-1494.jpg"
        for template in (
            "templates/1080x1080/image_zayden.html",
            "templates/1080x1920/image_zayden.html",
            "templates/1920x1080/image_zayden.html",
            "templates/1080x1920/static_sky.svg",
        ):
            self.assertTrue(Path(template).is_file(), template)

        async def render_html(ext):
            renderer = HTMLFrameGenerator(source)
            rendered = []
            original_replace = renderer._replace_parameters

            def capture(template, context):
                html = original_replace(template, context)
                rendered.append(html)
                return html

            with (
                tempfile.TemporaryDirectory() as folder,
                patch.object(renderer, "_replace_parameters", side_effect=capture),
                patch.object(HTMLFrameGenerator, "_ensure_browser",
                             new=AsyncMock(side_effect=RuntimeError("offline test"))),
            ):
                with self.assertRaisesRegex(RuntimeError, "offline test"):
                    await renderer.generate_frame(
                        "title", "caption", "", ext=ext, output_path=str(Path(folder) / "frame.png")
                    )
                return rendered[0]

        default_html = await render_html(None)
        self.assertIn(upstream_background, default_html)
        self.assertNotIn("static_sky.svg", default_html)
        custom_html = await render_html({"background": "static_sky.svg"})
        self.assertIn("static_sky.svg", custom_html)
        self.assertIn("file://", custom_html)

    async def test_codex_image_render_delegates_to_standard_pipeline(self):
        task_id = "20270101_000000_abcd"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / task_id
            root.mkdir()
            job = object.__new__(ImageJob)
            job.root = root
            job.plan = {
                "task_id": task_id, "text": "topic", "title": "title",
                "params": {"frame_template": "1920x1080/image_zayden.html"},
            }
            job.scenes = [{"id": 1, "narration": "scene", "image": "scene.png"}]
            job.ready = Mock(return_value=True)
            frame = SimpleNamespace(index=0)
            order = []

            async def initialize(ctx):
                ctx.storyboard = SimpleNamespace(frames=[frame])
                order.append("initialize_storyboard")

            async def produce(_):
                order.append("produce_assets")

            async def post(_):
                order.append("post_production")

            async def finalize(_):
                order.append("finalize")
                return "rendered"

            pipe = SimpleNamespace(
                initialize_storyboard=AsyncMock(side_effect=initialize),
                produce_assets=AsyncMock(side_effect=produce),
                post_production=AsyncMock(side_effect=post),
                finalize=AsyncMock(side_effect=finalize),
            )
            core = SimpleNamespace(pipelines={"standard": pipe})
            with patch("pixelle_video.services.image_job.get_task_final_video_path",
                       return_value=str(root / "final.mp4")):
                result = await job.render(core)

            self.assertEqual(result, "rendered")
            self.assertEqual(order, ["initialize_storyboard", "produce_assets", "post_production", "finalize"])
            self.assertEqual(frame.image_path, str(root / "scene.png"))


@unittest.skipUnless(os.name == "nt", "Windows isolation")
class TestRunner(unittest.IsolatedAsyncioTestCase):
    async def test_isolated_child_and_cleanup(self):
        with tempfile.TemporaryDirectory() as cwd:
            args = [sys._base_executable, "-I", "-c"]
            denied = ("import sys,subprocess\ntry: subprocess.run([sys.executable,'-V'])\n"
                      "except OSError: print('denied')")
            result = await run_cli(args + [denied], b"", cwd, 5)
            self.assertEqual(result[1].strip(), b"denied")
            sleeper = args + ["import time;time.sleep(60)"]
            with self.assertRaises(ProviderTimeout):
                await run_cli(sleeper, b"", cwd, 0.3)
            task = asyncio.create_task(run_cli(sleeper, b"", cwd, 10))
            await asyncio.sleep(0.3)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual((await run_cli(args + ["print(123)"], b"", cwd, 3))[1].strip(), b"123")
