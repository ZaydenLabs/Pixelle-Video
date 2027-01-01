"""Durable, explicitly submitted image plans for local Quick Create."""
import asyncio
import hashlib
import io
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from pixelle_video.models.media import MediaResult
from pixelle_video.utils.os_util import get_output_path, get_task_final_video_path
from pixelle_video.utils.template_util import parse_template_size
from . import codex_image as ci
from .llm_providers.base import provider_scope

STATE = "codex-images.json"


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dimensions(template):
    size = parse_template_size(template)
    if not Path(template).name.startswith("image_") or size not in ci.SIZES:
        raise ci.UnsupportedCapability("Choose a supported image template")
    return size


class ImageJob:
    def __init__(self, directory, plan):
        self.root = Path(directory).resolve()
        self.plan = plan
        if self.root.name != plan["task_id"]:
            raise ValueError("Wrong image job")
        self.size = dimensions(plan["params"]["frame_template"])
        self.scenes = plan["scenes"]

    @classmethod
    def load(cls, task_id):
        if not re.fullmatch(r"\d{8}_\d{6}_[a-fA-F0-9]{4}", task_id):
            raise ValueError("Invalid task ID")
        root = Path(get_output_path(task_id))
        if root.resolve().parent != Path(get_output_path()).resolve():
            raise ValueError("Unsafe task path")
        return cls(root, json.loads(ci.read_regular(root.absolute() / STATE)))

    @classmethod
    def create(cls, ctx, settings):
        job = cls(ctx.task_dir, dict(task_id=ctx.task_id, created=now(), title=ctx.title,
                                    text=ctx.input_text, params=ctx.params, style=settings.style, timeout_s=settings.timeout_s,
                                    transport=settings.transport, scenes=[]))
        for i, (line, prompt) in enumerate(zip(ctx.narrations, ctx.image_prompts, strict=True), 1):
            if not line.strip() or not prompt.strip():
                raise ValueError("Empty scene")
            job.scenes.append(dict(id=i, narration=line, prompt=prompt, status="pending",
                                   ratio=ci.SIZES[job.size].split()[1], provider=ci.WORKFLOW,
                                   history=[]))
        if not 1 <= len(job.scenes) <= settings.max_images or (job.root / STATE).exists():
            raise ValueError("Invalid or existing image plan")
        job.save()
        return job

    def save(self):
        atomic(self.root / STATE, json.dumps(self.plan, ensure_ascii=False, indent=2).encode())

    @contextmanager
    def exclusive(self):
        """Reject stale jobs and simultaneous submissions across local WebUI instances."""
        with (self.root / ".codex-images.lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise ci.ProviderError("This image job is already in use") from None
            current = json.loads(ci.read_regular(self.root / STATE))
            if current != self.plan:
                raise ci.ProviderError("Image plan changed. Reopen it before submitting.")
            yield

    def request(self, scene):
        return ci.image_prompt(scene["prompt"], self.plan["style"], self.size)

    def fingerprint(self, scene):
        return digest((scene["narration"] + "\n" + self.request(scene)).encode())

    def ready(self, scene):
        if scene.get("fingerprint") != self.fingerprint(scene):
            return False
        try:
            for key in ("original", "image"):
                filename = scene[key]
                if not re.fullmatch(r"scene_\d+_[a-f0-9]+(_fit)?\.(png|jpg|webp)", filename):
                    return False
                if digest(ci.read_regular(self.root / filename)) != scene[key + "_hash"]:
                    return False
            return True
        except (ci.InvalidImage, ci.MissingImage, KeyError):
            return False

    def publish(self, scene, data, provider, elapsed=0, usage=None):
        fmt, image = ci.inspect_image(data, None)
        prefix = f"scene_{scene['id']:03d}_{uuid4().hex}"
        original = self.root / (prefix + {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}[fmt])
        fitted = self.root / (prefix + "_fit.png")
        atomic(original, data)
        if abs(image.width * self.size[1] / (image.height * self.size[0]) - 1) > .06:
            scene.setdefault("rejected", []).append(dict(original=original.name, width=image.width,
                height=image.height, reason="WrongRatio", created=now(), seconds=elapsed, usage=usage))
            self.save()
            raise ci.WrongRatio("Aspect mismatch. Original preserved. Replace or regenerate explicitly.")
        out = io.BytesIO()
        ImageOps.fit(image, self.size, Image.Resampling.LANCZOS).save(out, format="PNG")
        atomic(fitted, out.getvalue())
        if scene.get("original"):
            scene["history"].append({k: scene.get(k) for k in (
                "original", "image", "provider", "fingerprint", "created", "usage")})
        scene.update(status="complete", provider=provider, original=original.name,
                     image=fitted.name, width=image.width, height=image.height,
                     original_hash=digest(data), image_hash=digest(out.getvalue()),
                     fingerprint=self.fingerprint(scene), created=now(), seconds=elapsed,
                     usage=usage or {}, failure=None)
        self.save()
        return MediaResult(media_type="image", url=str(fitted))

    async def generate(self, number, *, regenerate=False):
        scene = self.scenes[number - 1]
        if scene["id"] != number:
            raise ValueError("Invalid scene ID")
        if not regenerate:
            if self.ready(scene):
                return MediaResult(media_type="image", url=str(self.root / scene["image"]))
            if scene.get("original") or scene.get("rejected") or scene["status"] == "running":
                raise ci.InvalidImage("Review this scene before explicit regeneration")
        started = time.monotonic()
        scene.update(status="running", attempted=now(), failure=None, diagnostics={},
                     attempted_fingerprint=self.fingerprint(scene))
        self.save()
        try:
            data, usage = await ci.native_image(self.request(scene), self.plan["timeout_s"],
                                                diagnostics=scene["diagnostics"],
                                                transport=self.plan.get("transport", "app-server"))
            return self.publish(scene, data, ci.WORKFLOW, time.monotonic() - started, usage)
        except (Exception, asyncio.CancelledError) as exc:
            scene["diagnostics"]["error"] = type(exc).__name__
            scene.update(status="failed", failure=type(exc).__name__,
                         attempt_usage=getattr(exc, "usage", {}),
                         attempt_seconds=time.monotonic() - started)
            self.save()
            raise

    async def render(self, core, progress=None, audio=None):
        """Standard render from frozen text and validated assets, with no generation path."""
        from pixelle_video.pipelines.linear import PipelineContext
        if not all(self.ready(s) for s in self.scenes):
            raise ci.InvalidImage("Complete all images before rendering")
        pipe = core.pipelines["standard"]
        ctx = PipelineContext(input_text=self.plan["text"], params=self.plan["params"].copy(),
                              progress_callback=progress, title=self.plan["title"],
                              task_dir=str(self.root), task_id=self.root.name,
                              final_video_path=get_task_final_video_path(self.root.name),
                              narrations=[s["narration"] for s in self.scenes],
                              image_prompts=[None] * len(self.scenes))
        await pipe.initialize_storyboard(ctx)
        for frame, scene in zip(ctx.storyboard.frames, self.scenes, strict=True):
            frame.media_type = "image"
            frame.image_path = str(self.root / scene["image"])
            if audio:
                frame.audio_path, frame.duration = audio[frame.index]
        await pipe.produce_assets(ctx)
        await pipe.post_production(ctx)
        return await pipe.finalize(ctx)


async def prepare(core, form, settings):
    from pixelle_video.pipelines.linear import PipelineContext
    from pixelle_video.utils.content_generators import generate_image_prompts
    size = dimensions(form["frame_template"])
    params = {k: form[k] for k in ("title", "mode", "n_scenes", "split_mode", "bgm_path",
              "bgm_volume", "tts_voice", "tts_speed", "frame_template", "template_params")
              if form.get(k) is not None}
    params.update(media_width=size[0], media_height=size[1], media_workflow=ci.WORKFLOW,
                  tts_inference_mode="local")
    ctx = PipelineContext(input_text=form["text"], params=params)
    if not ctx.input_text.strip() or form.get("tts_inference_mode") != "local":
        raise ValueError("Use a non-empty topic/script and Edge TTS")
    if params.get("mode") == "generate" and params["n_scenes"] > settings.max_images:
        raise ValueError("Image limit exceeded")
    pipe = core.pipelines["standard"]
    with provider_scope():
        await pipe.setup_environment(ctx)
        await pipe.generate_content(ctx)
        if not 1 <= len(ctx.narrations) <= settings.max_images:
            raise ValueError("Image limit exceeded")
        await pipe.determine_title(ctx)
        ctx.image_prompts = await generate_image_prompts(
            core.llm, ctx.narrations, max_retries=1, visual_context=json.dumps({
                "title": ctx.title, "topic": ctx.input_text[:500], "style": settings.style,
                "composition": ci.SIZES[size]}, ensure_ascii=False))
    return ImageJob.create(ctx, settings)
