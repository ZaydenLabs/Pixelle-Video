import asyncio
import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from PIL import Image, ImageOps
from pixelle_video.config import config_manager
from pixelle_video.config.schema import CodexImageConfig, PixelleVideoConfig
from pixelle_video.services import codex_image as ci
from pixelle_video.services.image_job import ImageJob, dimensions, prepare
from pixelle_video.services.llm_providers.base import AuthenticationError, ProviderTimeout
from pixelle_video.services.media import MediaService

ASSET = Path(os.environ.get("PIXELLE_TEST_IMAGE", "output/scene_001.png"))
PORTRAIT = (1080, 1920)


def messages(last):
    return io.BytesIO(b"".join(json.dumps(e).encode()+b"\n" for e in [
        {"id": 1, "result": {}}, {"id": 2, "result": {"data": []}},
        {"id": 3, "result": {"model":"gpt-6.3-astra","sandbox": {"type": "readOnly", "networkAccess": False},
         "thread": {"id": "new", "ephemeral": True}, "modelProvider": "openai",
         "approvalPolicy": "never", "cwd": os.getcwd()}},
        {"id": 5, "result": {"data": [{"name": k,"enabled":False} for k in ci.TOOLS_OFF] +
                                      [{"name":"image_generation","enabled":True}]}},
        {"id": 6, "result": {"data":[{"skills":[{"name":"imagegen","scope":"system",
             "path":"imagegen/SKILL.md","enabled":True}]}]}}, last]))


class ImageTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="test with spaces ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.data = (ASSET if ASSET.exists() else Path("resources/example.png")).read_bytes()

    def job(self):
        ctx = SimpleNamespace(task_dir=self.root, task_id=self.root.name, input_text="traffic",
                              title="Example", narrations=["one","two"], image_prompts=["city","roads"],
                              params={"frame_template": "1080x1920/image_zayden.html"})
        return ImageJob.create(ctx, CodexImageConfig())

    def test_formats(self):
        for fmt, size in zip(("JPEG", "PNG", "WEBP"), ci.SIZES):
            buf = io.BytesIO()
            with Image.open(io.BytesIO(self.data)) as im:
                ImageOps.fit(im.convert("RGB"), size).save(buf, fmt)
            got, photo = ci.inspect_image(buf.getvalue(), size)
            self.assertEqual((got, photo.size), (fmt, size))
        with self.assertRaises(ci.WrongRatio):
            ci.inspect_image(buf.getvalue(), PORTRAIT)
        with self.assertRaises(ci.UnsupportedCapability):
            dimensions("1080x1920/static_default.html")

    def test_invalid(self):
        for bad in (b"", b"<html>", b"<svg/>", b"not an image", self.data[:600]):
            with self.assertRaises(ci.InvalidImage):
                ci.inspect_image(bad, PORTRAIT)
        with self.assertRaises(ci.MissingImage):
            ci.read_regular(self.root / "missing")
        with self.assertRaises(ci.InvalidImage):
            ci.read_regular(Path("../file"))
        target = self.root / "copy"
        target.write_bytes(self.data)
        alias = self.root / "alias"
        os.link(target, alias)
        with self.assertRaises(ci.InvalidImage):
            ci.read_regular(alias)
        with patch.object(ci.stat, "S_ISLNK", return_value=True):
            with self.assertRaises(ci.InvalidImage):
                ci.read_regular(target)

    def test_typed_failures(self):
        for reason, error in [("quota", ci.QuotaExceeded), ("unauthorized", AuthenticationError),
                              ("approval denied", ci.ApprovalRejected),
                              ("not enabled", ci.UnsupportedCapability)]:
            with self.assertRaises(error):
                ci.fail(reason)
        with patch.dict(os.environ, {"LOCALAPPDATA": ""}), self.assertRaises(ci.Unavailable):
            ci.executable()

    async def test_mock_process(self):
        prompt = ci.image_prompt("đường cao tốc & | $()", "ảnh", PORTRAIT)
        async def mock(argv, data, cwd, timeout, **opts):
            if "features" in argv:
                return 0, b"\n".join(k.encode()+b" stable false" for k in ci.TOOLS_OFF) + b"\nimage_generation stable true", b""
            self.assertNotIn(prompt, argv)
            self.assertIn("--stdio", argv)
            self.assertIn("shell_tool", argv)
            source = messages({"method": "item/completed", "params": {"threadId": "new",
                "item": {"id": "img", "type": "imageGeneration", "status": "completed",
                         "result": base64.b64encode(self.data).decode()}}})
            payload = source.getvalue().replace(json.dumps(os.getcwd()).encode(), json.dumps(cwd).encode())
            output = io.BytesIO()
            usage = opts["protocol"](output, io.BytesIO(payload + b"invalid final message\n"))
            self.assertIn("đường".encode(), output.getvalue())
            with self.assertRaises(ci.InvalidResponse):
                opts["protocol"](io.BytesIO(), io.BytesIO(b"junk\n"))
            return usage

        with patch.object(ci, "executable", return_value="codex.exe"), patch.object(
                ci.CodexProvider, "_check"), patch.object(ci, "run_cli", side_effect=mock):
            self.assertEqual((await ci.native_image(prompt, 90))[0], self.data)

    def test_missing_native(self):
        with self.assertRaises(ci.MissingImage):
            ci.exchange(io.BytesIO(), messages({"method":"turn/completed",
                        "params":{"threadId":"new","turn":{}}}), Path.cwd(), "test")

    def test_missing_diagnostics(self):
        wire = messages({"method":"item/completed","params":{"threadId":"new",
            "item":{"type":"agentMessage","text":"image_gen not available SECRET_abc123"}}})
        trace = {}
        wire = io.BytesIO(wire.getvalue() + json.dumps({"method":"turn/completed",
            "params":{"threadId":"new","turn":{"status":"completed"}}}).encode() + b"\n")
        sent = io.BytesIO()
        with self.assertRaises(ci.UnsupportedCapability):
            ci.exchange(sent, wire, Path.cwd(), "test", trace)
        self.assertIn("not available", trace["message_signals"])
        self.assertEqual(trace["turn_status"], "completed")
        self.assertNotIn("SECRET", json.dumps(trace))
        self.assertEqual(json.loads(sent.getvalue().splitlines()[-1])["params"]["input"][1]["type"], "skill")

    def test_usage_limit_event(self):
        event = {"method":"item/completed","params":{"threadId":"new",
            "item":{"id":"i","type":"imageGeneration","status":"failed",
                    "failure":{"type":"usageLimitExceeded","limitId":"SECRET"},
                    "savedPath":"SECRET","result":"SECRET"}}}
        trace = {}
        with self.assertRaises(ci.QuotaExceeded):
            ci.exchange(io.BytesIO(), messages(event), Path.cwd(), "test", trace)
        self.assertEqual(trace["payload_chars"], 6)
        self.assertNotIn("SECRET", json.dumps(trace))

    def test_quota_word_is_not_quota_error(self):
        wire = messages({"method":"item/completed","params":{"threadId":"new","item":{
            "type":"agentMessage","text":"Image generation tool unavailable. No quota used."}}})
        end = {"method":"turn/completed","params":{"threadId":"new","turn":{"status":"completed"}}}
        with self.assertRaises(ci.UnsupportedCapability):
            ci.exchange(io.BytesIO(),io.BytesIO(wire.getvalue()+json.dumps(end).encode()+b"\n"),
                        Path.cwd(),"test")

    async def test_workspace_transport(self):
        sid = "019bc456-6150-7000-8045-012345678901"
        directory = self.root / "native" / sid
        directory.mkdir(parents=True)
        photo = directory / "result.png"
        async def mock(argv, data, cwd, timeout, **kwargs):
            if "features" in argv:
                return 0, b"\n".join(k.encode()+b" stable false" for k in ci.TOOLS_OFF) + b"\nimage_generation stable true", b""
            self.assertEqual(argv[1],"exec")
            self.assertNotIn("tools.image_generation",str(argv))
            self.assertIn("workspace-write",argv)
            self.assertIn("shell_tool",argv)
            self.assertNotIn("SECRET",str(argv))
            self.assertTrue(data.startswith(b"$imagegen"))
            root = Path(cwd)
            self.assertFalse(list(root.iterdir()))
            photo.write_bytes(self.data)
            events = [{"type":"thread.started","thread_id":sid},
                      {"type":"item.started","item":{"type":"tool_call","tool":"image_generation","id":"i"}},
                      {"type":"item.completed","item":{"type":"tool_call","tool":"image_generation","id":"i"}},
                      {"type":"item.completed","item":{"type":"agent_message","text":str(photo)}},
                      {"type":"turn.completed","usage":{"output_tokens":13}}]
            return 0, b"\n".join(json.dumps(e).encode() for e in events), b"SECRET"
        trace = {}
        with patch.dict(os.environ,{"CODEX_HOME":str(self.root)}), patch.object(
                ci,"executable",return_value="codex.exe"), patch.object(
                ci.CodexProvider,"_check"), patch.object(ci,"run_cli",side_effect=mock) as cli:
            data, usage = await ci.native_image(ci.image_prompt("SECRET", "", PORTRAIT),
                                               30, diagnostics=trace, transport="exec")
            self.assertEqual(usage, {"output_tokens":13})
            self.assertEqual(data,self.data)
            self.assertEqual(cli.await_count,2)
            self.assertNotIn("SECRET",str(trace))
            self.assertNotIn(str(photo),str(trace))
            with self.assertRaises(ci.InvalidImage):
                ci._exec_artifact(str(photo),sid[:-1]+"2",0)
            with self.assertRaises(ci.InvalidImage):
                ci._exec_artifact(str(photo),sid,photo.stat().st_mtime+15)
            with self.assertRaises(ci.InvalidImage):
                ci._exec_artifact(str(directory/"auth.json"),sid,0)
            with self.assertRaises(ci.InvalidImage):
                ci._exec_artifact(str(self.root.parent/sid/"result.png"),sid,0)

    def test_code_mode_requires_verified_host_and_fresh_image(self):
        sid = "11111111-1111-1111-1111-111111111111"
        home = self.root / "home"
        workspace = self.root / "workspace"
        workspace.mkdir()
        photo = home / "images" / sid / "scene.png"
        photo.parent.mkdir(parents=True)
        events = [{"type":"thread.started","thread_id":sid},
                  {"type":"item.started","item":{"type":"tool_call","tool":"exec","id":"a"}},
                  {"type":"item.completed","item":{"type":"tool_call","tool":"exec","id":"a"}},
                  {"type":"item.completed","item":{"type":"agent_message","text":str(photo)}},
                  {"type":"turn.completed"}]
        data = b"\n".join(json.dumps(e).encode() for e in events)
        trace = {}
        with patch.dict(os.environ, {"CODEX_HOME":str(home)}):
            with self.assertRaises(ci.UnsupportedCapability):
                ci.exec_result(workspace,0,0,data,b"",trace)
            self.assertEqual(trace["rejected_tool"],"exec")
            with self.assertRaises(ci.MissingImage):
                ci.exec_result(workspace,0,0,data,b"",{"image_host_verified":True})
            photo.write_bytes(self.data)
            with self.assertRaises(ci.MissingImage):
                ci.exec_result(workspace,0,0,data,b"",{"image_host_verified":True})
            events[2:2] = [{"type":kind,"item":{"type":"tool_call","tool":"image_generation","id":"img"}}
                           for kind in ("item.started","item.completed")]
            data = b"\n".join(json.dumps(e).encode() for e in events)
            self.assertEqual(ci.exec_result(workspace,0,0,data,b"",{"image_host_verified":True})[0],self.data)

    @unittest.skipUnless(os.name == "nt", "Windows process gate")
    async def test_image_host_blocks_unrelated_process(self):
        import sys
        host = Path(ci.executable()).with_name("codex-code-mode-host.exe")
        marker = self.root / "invalid"
        (self.root / "exec").write_text(
            "import subprocess,sys; subprocess.run([sys.executable,'-c',"
            "\"open('invalid','w').close()\"])")
        trace = {}
        with patch("pixelle_video.services.llm_providers.codex.executable",return_value=sys._base_executable), \
                patch.object(Path,"with_name",return_value=host), self.assertRaises(ci.UnsupportedCapability):
            await ci.run_cli([sys._base_executable,"exec"],b"",self.root,10,
                             image_exec=True,diagnostics=trace)
        self.assertTrue(trace["child_rejected"])
        self.assertFalse(marker.exists())

    def test_exec_preserves_terminal_diagnostics_after_rejection(self):
        trace = {}
        events = [{"type":"item.completed","item":{"type":"tool_call","tool":"SECRET"}},
                  {"type":"item.completed","item":{"type":"agent_message","text":"unavailable SECRET"}},
                  {"type":"turn.completed","usage":{"output_tokens":19}}]
        with self.assertRaises(ci.UnsupportedCapability) as error:
            ci.exec_result(self.root,0,0,b"\n".join(json.dumps(e).encode() for e in events),
                           b"SECRET",trace)
        self.assertEqual(error.exception.usage, {"output_tokens":19})
        self.assertEqual(trace["turn_status"],"completed")
        self.assertEqual(trace["rejected_item"],"tool_call")
        self.assertIn("unavailable",trace["message_signals"])
        self.assertNotIn("SECRET",str(trace))

    def test_exec_requires_one_native_completion(self):
        end = [{"type":"item.completed","item":{"type":"agent_message","text":"result.png"}},
               {"type":"turn.completed"}]
        def tool(i):
            return {"type":"item.completed","item":{"type":"tool_call","id":i,"tool":"image_generation"}}
        for items, error in (([],ci.MissingImage),([tool("1"),tool("2")],ci.UnsupportedCapability)):
            with self.assertRaises(error):
                ci.exec_result(self.root,0,0,b"\n".join(json.dumps(e).encode() for e in items+end),b"",{})

    def test_exec_unrecognized_tool_with_quota_signal(self):
        trace = {}
        events = [{"type":kind,"item":{"type":"tool_call","tool":"PRIVATE","id":"i"}}
                  for kind in ("item.started","item.completed")]
        events += [{"type":"item.completed","item":{"type":"agent_message",
                    "text":"No image. Image generation unavailable. Quota error."}},
                   {"type":"turn.completed","usage":{"output_tokens":190}}]
        with self.assertRaisesRegex(ci.UnsupportedCapability,"unconfirmed"):
            ci.exec_result(self.root,0,0,b"\n".join(json.dumps(e).encode() for e in events),
                           b"approval policy",trace)
        self.assertEqual(len(trace["rejected_tool_sha256"]),64)
        self.assertNotIn("PRIVATE",str(trace))
        self.assertIn("quota error",trace["final_signals"])
        self.assertFalse(trace["png_hint"])
        self.assertNotIn("tool_completed",trace)

    def test_exec_rejects_file_changes_and_ambiguity(self):
        with self.assertRaises(ci.MissingImage):
            ci.exec_result(self.root,0,0,b"",b"",{})
        (self.root/"first.png").write_bytes(self.data)
        with self.assertRaises(ci.UnsupportedCapability):
            ci.exec_result(self.root,0,0,b'{"type":"item.completed","item":{"type":"file_change"}}',b"",{})
        (self.root/"second.png").write_bytes(self.data)
        with self.assertRaises(ci.InvalidImage):
            ci.exec_result(self.root,0,0,b"",b"",{})

    def test_saved_path_event(self):
        source = self.root / "typed image.png"
        source.write_bytes(self.data)
        event = {"method":"item/completed","params":{"threadId":"new",
                 "item":{"type":"imageGeneration","status":"completed","id":"i",
                         "savedPath":str(source)}}}
        with patch.object(Path, "cwd", return_value=self.root), patch.object(os, "getcwd",return_value=str(self.root)):
            ci.exchange(io.BytesIO(), messages(event), self.root, "test")
        self.assertEqual((self.root/"generated.bin").read_bytes(), self.data)

    async def test_one_plan_per_batch(self):
        from pixelle_video.pipelines.standard import StandardPipeline
        llm = AsyncMock(return_value=json.dumps({"image_prompts":["rainy city","a train"]}))
        core = SimpleNamespace(llm=llm, config={}, tts=None, media=None, video=None)
        core.pipelines = {"standard":StandardPipeline(core)}
        form = dict(text="Traffic moves.\n\nTrains stop.", mode="fixed", title="Transit",
                    split_mode="paragraph", tts_inference_mode="local",
                    frame_template="1080x1920/image_zayden.html")
        with patch("pixelle_video.pipelines.standard.create_task_output_dir",
                   return_value=(self.root, self.root.name)), patch.object(ci, "native_image") as cli:
            job = await prepare(core, form, CodexImageConfig())
            self.assertEqual(len(job.scenes), 2)
            llm.assert_awaited_once()
            self.assertIn("Transit", llm.await_args.kwargs["prompt"])
            cli.assert_not_called()

    async def test_stop_after_quota(self):
        from web.components.codex_images import Submission
        core = SimpleNamespace(media=SimpleNamespace(codex_image=AsyncMock(side_effect=ci.QuotaExceeded())))
        item = Submission(core, self.job(), [1,2], False)
        item.thread.start()
        item.thread.join(5)
        self.assertIn("QuotaExceeded", item.error)
        core.media.codex_image.assert_awaited_once()

    @unittest.skipUnless(os.name == "nt", "Windows Job Object")
    async def test_protocol_timeout_cancel(self):
        import sys
        argv = [sys._base_executable, "-c", "import time;time.sleep(60)"]
        def read(stdin, stdout):
            return stdout.read(1)
        with self.assertRaises(ProviderTimeout):
            await ci.run_cli(argv, b"", self.root, .3, protocol=read)
        task = asyncio.create_task(ci.run_cli(argv, b"", self.root, 3, protocol=read))
        await asyncio.sleep(.25)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        result = await ci.run_cli(argv[:2] + ["print(7)"], b"", self.root, 3, protocol=read)
        self.assertEqual(result, b"7")

    async def test_resume(self):
        job = self.job()
        if not ASSET.exists():
            self.skipTest("Requires verified portrait fixture")
        with patch.object(ci, "native_image", return_value=(self.data, {})) as generate:
            await job.generate(1)
            old = job.scenes[0]["original"]
            job = ImageJob(self.root, json.loads((self.root/"codex-images.json").read_text()))
            await job.generate(1)
            generate.assert_awaited_once()
            await job.generate(1, regenerate=True)
            self.assertTrue((self.root/old).exists())
            self.assertEqual(generate.await_count, 2)
            job.plan["style"] = "other"
            with self.assertRaises(ci.InvalidImage):
                await job.generate(1)
            job.publish(job.scenes[0], self.data, "manual")
            self.assertTrue(job.ready(job.scenes[0]))
            for error in (ci.QuotaExceeded, ProviderTimeout, asyncio.CancelledError):
                generate.side_effect = error()
                with self.assertRaises(error):
                    await job.generate(2)
                self.assertEqual(job.scenes[1]["failure"], error.__name__)
                self.assertTrue(job.ready(job.scenes[0]))
            job.scenes[1]["status"] = "running"
            with self.assertRaises(ci.InvalidImage):
                await job.generate(2)

    async def test_no_rest_dispatch(self):
        with patch.object(ci, "native_image") as generate:
            with self.assertRaises(ValueError):
                await MediaService.__call__(SimpleNamespace(), prompt="test", workflow=ci.WORKFLOW)
            generate.assert_not_called()

    def test_passive_ui(self):
        from streamlit.testing.v1 import AppTest
        cfg = PixelleVideoConfig(llm={"provider":"codex"}, codex_image={"preferred":True})
        with patch.object(config_manager, "config", cfg), patch.object(ci, "native_image") as gen:
            app = AppTest.from_string("""
from unittest.mock import patch
import streamlit as st
import runpy
from pathlib import Path
original = st.get_option
with patch.object(st, "get_option", lambda k: "127.0.0.1" if k == "server.address" else original(k)):
    runpy.run_path(str(next(Path("web/pages").glob("*Home.py"))), run_name="__main__")
""")
            app.run(timeout=30)
            app.radio(key="template_type_selector").set_value("image").run(timeout=30)
            self.assertFalse(app.exception)
            self.assertEqual(app.radio(key="standard_image_workflow_source").value, "codex")
            self.assertTrue(app.button(key="ci_plan"))
            gen.assert_not_called()

    def test_config(self):
        with patch.object(config_manager, "config_path", self.root/"cfg.yaml"), patch.object(
                config_manager, "config", PixelleVideoConfig()):
            config_manager.update({"codex_image":{"max_images":3,"preferred":True}})
            config_manager.save()
            config_manager.reload()
            self.assertEqual(config_manager.config.codex_image.max_images, 3)
            self.assertTrue(config_manager.config.codex_image.preferred)
