"""Explicit control, live, replay and offline render checks. Run as a module."""
import argparse
import asyncio
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

from pixelle_video.config import config_manager
from pixelle_video.config.schema import PixelleVideoConfig
from pixelle_video.service import PixelleVideoCore
from pixelle_video.services.frame_html import HTMLFrameGenerator
from pixelle_video.services.llm_providers.codex import CodexProvider
from pixelle_video.services.llm_providers.cli_runner import run_cli
from pixelle_video.services.llm_providers.base import ProviderResult

CACHE = Path("output/agent-verification.json")
TOPIC = "How Artificial Intelligence Is Changing Our World"


# Independent fixed script for testing the real media path when inference fails.
FIXED = [
    "Before you wake up, AI has already helped sort the spam from your inbox.",
    "On your commute, navigation apps predict traffic by comparing thousands of recent journeys.",
    "In hospitals, software can flag unusual patterns on scans for a doctor to review.",
    "Farmers use camera images to find thirsty crops and direct water where it matters.",
    "Live captions help people follow conversations in noisy rooms or across language barriers.",
    "At work, a rough set of meeting notes can become a first draft in seconds.",
    "But a confident answer can still contain invented facts, so check the original sources.",
    "Training data can also carry old biases into new decisions about jobs or loans.",
    "Who can challenge an automated decision, and who takes responsibility when it goes wrong?",
    "The choices we make today will shape whose lives artificial intelligence improves tomorrow.",
]


def check_video(result, count):
    path = Path(result.video_path)
    assert path.stat().st_size > 0
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
    ]))
    streams = {s["codec_type"]: s for s in info["streams"]}
    assert streams["video"]["width"] == 1080 and streams["video"]["height"] == 1920
    assert float(streams["audio"]["duration"]) > 0
    assert len(result.storyboard.frames) == count
    duration = float(info["format"]["duration"])
    assert abs(sum(frame.duration for frame in result.storyboard.frames) - duration) < 1.5
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(path), "-f", "null", "-"], check=True)
    print("Verified", path, count, duration, streams["video"]["codec_name"], streams["audio"]["codec_name"])


async def verify(mode):
    config_manager.config = PixelleVideoConfig(llm={"provider": "codex", "timeout_s": 180})
    core = PixelleVideoCore()
    await core.initialize()
    generate = CodexProvider.generate
    live = 0

    async def capture(argv, data, cwd, timeout):
        # Keep only this public example's final answer and event types for
        # offline parser debugging. Never persist stderr, reasoning or tool data.
        result = await run_cli(argv, data, cwd, timeout)
        if "exec" in argv:
            path = Path(cwd, "answer.txt")
            if path.is_file() and path.stat().st_size < 65536 and path.resolve() == path:
                CACHE.with_suffix(".answer").write_bytes(path.read_bytes())
            for line in result[1].splitlines():
                try:
                    row = json.loads(line)
                    kind = row.get("type")
                    tag = row.get("item", {}).get("type")
                    if kind == "turn.completed":
                        print("Counts", {k: v for k, v in row.get("usage", {}).items()
                                         if k.endswith("_tokens") and type(v) is int})
                    if kind in {"item.started", "item.updated", "item.completed"} and tag in {
                        "agent_message", "reasoning", "error", "todo_list", "tool_call",
                        "command_execution", "function_call_output", "file_change", "mcp_tool_call",
                    }:
                        print("Event", kind, tag)
                except (ValueError, AttributeError):
                    pass
        return result

    async def response(provider, request):
        nonlocal live
        assert request.operation == "narrations"
        if mode == "offline":
            return ProviderResult(json.dumps({"narrations": [f"Sample scene {i}" for i in range(10)]}))
        if mode == "replay":
            return ProviderResult(CACHE.read_text(encoding="utf8"))
        assert mode == "live" and not CACHE.exists() and not live
        live += 1
        # Only this call may consume account quota. Retain the final answer before TTS.
        with patch("pixelle_video.services.llm_providers.codex.run_cli", capture):
            output = await generate(provider, request)
        CACHE.write_text(output.text, encoding="utf8")
        return output

    async def audio(**kwargs):
        path = kwargs["output_path"]
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.4", path], check=True)
        return path

    if mode == "offline":
        core.tts = audio
    try:
        with (patch.object(CodexProvider, "generate", response),
              patch("openai.AsyncOpenAI", side_effect=AssertionError("API forbidden")) as api,
              patch.object(core, "media", side_effect=AssertionError("Media forbidden")) as media,
              patch.object(core, "_get_or_create_comfykit", side_effect=AssertionError("Workflow forbidden"))):
            control = mode == "control"
            fixed = mode == "fixed"
            result = await core.generate_video(
                text="Artificial intelligence is changing our world." if control else "\n\n".join(FIXED) if fixed else TOPIC,
                title="The AI Revolution", mode="fixed" if control or fixed else "generate",
                n_scenes=10, frame_template="1080x1920/static_default.html",
                tts_inference_mode="local", tts_voice="en-US-GuyNeural", tts_speed=1.0,
                media_workflow=None, bgm_path=None,
            )
            api.assert_not_called()
            media.assert_not_called()
            assert core.llm.invocations["codex"] == int(not (control or fixed))
            check_video(result, 1 if control else 10)
    finally:
        print("Live requests", live, "provider calls", core.llm.invocations, "usage", core.llm.token_usage)
        await HTMLFrameGenerator.close_browser()
        await core.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["control", "fixed", "offline", "live", "replay"])
    asyncio.run(verify(parser.parse_args().mode))
