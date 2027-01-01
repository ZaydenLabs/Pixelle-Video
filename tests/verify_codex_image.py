"""Explicit single-scene render. Only live and live-exec start a new image turn."""
import argparse
import asyncio
import io
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageOps
from pixelle_video.config import config_manager
from pixelle_video.config.schema import CodexImageConfig, PixelleVideoConfig
from pixelle_video.service import PixelleVideoCore
from pixelle_video.services.frame_html import HTMLFrameGenerator
from pixelle_video.services.image_job import ImageJob
from pixelle_video.utils.os_util import create_task_output_dir
from tests.test_codex_image import ASSET

TEXT = ("A cinematic photorealistic wide aerial photograph of a modern metropolitan highway "
        "interchange at sunset, realistic traffic, glowing vehicle lights, city "
        "skyline, professional documentary photography, horizontal 16:9 widescreen "
        "composition, no text, no logos, no watermark.")
SOURCE = Path("output/20261231_075347_3638")


def verify(job, video, seconds):
    info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                              "-show_format", "-of", "json", video]))
    v, a = [next(s for s in info["streams"] if s["codec_type"] == kind) for kind in ("video", "audio")]
    assert (v["width"], v["height"]) == job.size
    assert abs(float(v["duration"]) - float(a["duration"])) < .15
    assert abs(float(info["format"]["duration"]) - seconds) < .15
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-i", video]
    subprocess.run(cmd + ["-f", "null", "-"], check=True)
    audio = np.frombuffer(subprocess.check_output(cmd + ["-vn", "-f", "f32le", "-"]), dtype="<f4")
    assert np.mean(audio**2) > 1e-5
    w, h = (x//4 for x in job.size)
    frames = np.frombuffer(subprocess.check_output(cmd + [
        "-vf", f"fps=2,scale={w}:{h}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]), np.uint8
    ).reshape(-1, h, w, 3)
    assert len(frames) > 5 and min(f.std() for f in frames) > 9
    original = Image.open(job.root / job.scenes[0]["original"]).convert("RGB")
    expected = np.asarray(ImageOps.fit(original, (w,h)), dtype=float)
    region = slice(int(.32*h), int(.48*h))
    mae = np.abs(frames[:,region] - expected[region]).mean()
    assert mae < 15, mae
    print("VERIFIED", video, job.size, info["format"]["duration"], "MAE", round(mae,2),
          "audio RMS", round(float(np.sqrt(np.mean(audio**2))),4))


async def main(mode):
    config_manager.config = PixelleVideoConfig(llm={"provider":"codex"})
    core = PixelleVideoCore()
    await core.initialize()
    frame = json.loads((SOURCE/"storyboard.json").read_text(encoding="utf8"))["frames"][0]
    try:
        with (patch("openai.AsyncOpenAI", side_effect=AssertionError),
              patch("openai.OpenAI", side_effect=AssertionError),
              patch.object(core, "api_media", side_effect=AssertionError),
              patch.object(core, "_get_or_create_comfykit", side_effect=AssertionError),
              patch.object(core, "tts", side_effect=AssertionError)):
            if mode in ("portrait","landscape","square","live","live-exec"):
                folder, task = create_task_output_dir()
                size = {"portrait":"1080x1920","square":"1080x1080"}.get(mode, "1920x1080")
                ctx = SimpleNamespace(task_id=task, task_dir=folder, title="The AI Revolution",
                    input_text="How Artificial Intelligence Is Changing Our World",
                    params={"frame_template":size+"/image_zayden.html","media_workflow":"codex/image",
                            "tts_voice":"en-US-GuyNeural","tts_speed":1.0,"tts_inference_mode":"local"},
                    narrations=[frame["narration"].replace("？","?")], image_prompts=[TEXT])
                job = ImageJob.create(ctx, CodexImageConfig(style="Professional documentary photography",
                    transport="exec" if mode == "live-exec" else "app-server", max_images=1))
                print("TASK", task, flush=True)
                if mode in ("live", "live-exec"):
                    await core.media.codex_image(job, 1)
                else:
                    data = ASSET.read_bytes()
                    if mode != "portrait":
                        # Fit the existing photograph without cropping for ratio test fixtures.
                        buf = io.BytesIO()
                        ImageOps.pad(Image.open(io.BytesIO(data)), job.size, color="#142737").save(buf,"PNG")
                        data = buf.getvalue()
                    job.publish(job.scenes[0], data, "manual")
            else:
                job = ImageJob.load(mode)
            scene = job.scenes[0]
            if scene["provider"] == "codex/image":
                assert scene["diagnostics"]["image_bytes"] > 0
                assert scene["width"] > scene["height"]
                assert (job.root / scene["original"]).read_bytes() != ASSET.read_bytes()
                job = ImageJob.load(job.root.name)
                with patch("pixelle_video.services.codex_image.native_image", side_effect=AssertionError):
                    await core.media.codex_image(job, 1)
            print("IMAGE",scene["original"],scene["usage"],flush=True)
            result = await job.render(core, audio=[(str((SOURCE/"frames/01_audio.mp3").resolve()),
                                                    frame["duration"])])
            assert not sum(core.llm.invocations.values())
            verify(job, result.video_path, frame["duration"])
    finally:
        await HTMLFrameGenerator.close_browser()
        await core.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", help="portrait, square, landscape, live, live-exec or task ID for render only")
    asyncio.run(main(parser.parse_args().mode))
