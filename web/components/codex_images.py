"""Local Quick Create controls. No generation on rerun."""
import asyncio
import threading
from pathlib import Path

import streamlit as st

from pixelle_video.config import config_manager
from pixelle_video.config.schema import CodexImageConfig
from pixelle_video.services import codex_image as ci
from pixelle_video.services.image_job import ImageJob, STATE, dimensions, prepare
from pixelle_video.utils.os_util import get_output_path
from web.i18n import tr
from web.utils.async_helpers import run_async


def controls(template):
    saved = config_manager.config.codex_image
    st.info(ci.SIZES[dimensions(template)])
    try:
        ci.executable()
        st.caption(tr("ci.available"))
    except ci.Unavailable as exc:
        st.warning(str(exc))
    options = CodexImageConfig(
        transport=st.selectbox("Codex CLI", ["app-server", "exec"],
                               index=int(saved.transport == "exec"),
                               format_func=lambda value: "exec · workspace-write" if value == "exec"
                               else "app-server · read-only"),
        timeout_s=st.number_input(tr("ci.timeout"), 30, 1800, saved.timeout_s),
        max_images=st.number_input(tr("ci.max"), 1, 30, saved.max_images),
        style=st.text_area(tr("ci.style"), saved.style, max_chars=500),
        preferred=st.checkbox(tr("ci.preferred"), saved.preferred),
    )
    if st.button(tr("ci.save")):
        config_manager.update({"codex_image": options.model_dump()})
        config_manager.save()
        st.success(tr("ci.saved"))
    st.warning(tr("ci.quota"))
    return options


# One active submission per WebUI process, including across browser refreshes.
_lock = threading.Lock()
_active = None


class Submission:
    def __init__(self, core, job, numbers, regenerate, timeout_s=None):
        self.job_id = job.root.name
        self.scene = 0
        self.stop = threading.Event()
        self.error = None

        async def process():
            for number in numbers:
                self.scene = number
                if self.stop.is_set():
                    raise asyncio.CancelledError
                task = asyncio.create_task(core.media.codex_image(job, number, regenerate=regenerate))
                while not task.done():
                    if self.stop.is_set():
                        task.cancel()
                        break
                    await asyncio.wait({task}, timeout=.15)
                await task

        def worker():
            try:
                with job.exclusive():
                    if timeout_s is not None:
                        job.plan["timeout_s"] = timeout_s
                    asyncio.run(process())
            except (Exception, asyncio.CancelledError) as exc:
                self.error = type(exc).__name__
                if isinstance(exc, ci.ProviderError):
                    self.error += " · " + str(exc)

        self.thread = threading.Thread(target=worker, daemon=True)


@st.fragment(run_every=1)
def monitor():
    global _active
    current = _active
    if current is None:
        st.rerun()
    st.info(f"{current.job_id} · {tr('ci.scene')} {current.scene}")
    if st.button(tr("ci.stop")):
        current.stop.set()
    if not current.thread.is_alive():
        with _lock:
            if _active is current:
                _active = None
        st.session_state.ci_notice = current.error
        st.rerun()


def render_jobs(core, form):
    settings = form["codex_settings"]
    if st.get_option("server.address") not in ("127.0.0.1", "::1"):
        st.error(tr("settings.llm.loopback"))
        return
    if _active:
        monitor()
        return
    if form.get("batch_mode") or form.get("tts_inference_mode") != "local":
        st.warning(tr("ci.single"))
        return
    with st.container(border=True):
        st.subheader("Codex Image Generation")
        if notice := st.session_state.pop("ci_notice", None):
            st.error(notice)
        try:
            if st.button(tr("ci.plan"), key="ci_plan", disabled=not form.get("text")):
                if not config_manager.validate():
                    st.warning(tr("settings.not_configured"))
                    return
                job = run_async(prepare(core, form, settings))
                st.session_state.ci_job = job.root.name
            jobs = sorted((p.parent.name for p in Path(get_output_path()).glob("*/" + STATE)),
                          reverse=True)
            selected = st.selectbox(tr("ci.resume"), jobs, index=None, key="ci_job")
            if selected:
                show_job(core, ImageJob.load(selected), settings, form)
        except (ValueError, OSError, ci.ProviderError) as exc:
            st.error(f"{type(exc).__name__} · {exc}" if isinstance(exc, ci.ProviderError)
                     else tr("ci.error") + " " + type(exc).__name__)


def show_job(core, job, settings, form):
    global _active
    plan = job.plan
    st.caption("Codex CLI · " + plan.get("transport", "app-server"))
    key = job.root.name
    st.text(f"{plan['title']} · {plan['params']['frame_template']}\n{plan['style']}")
    st.caption(tr("ci.frozen"))
    if (form.get("text") != plan["text"] or form.get("frame_template") != plan["params"]["frame_template"]
            or any(form.get(k) != plan["params"].get(k) for k in ("title","mode","n_scenes","split_mode","template_params"))
            or plan["style"] != settings.style):
        st.warning(tr("ci.changed"))
    pending = []
    for scene in job.scenes:
        ready = job.ready(scene)
        if not ready:
            pending.append(scene["id"])
        st.text(f"{scene['id']} · {scene['status']} · {scene.get('failure') or ''}")
    st.info(f"{tr('ci.count')} {len(pending)} / {len(job.scenes)}")
    idx = st.selectbox(tr("ci.scene"), range(1, len(job.scenes)+1), key="scene_"+key)
    scene = job.scenes[idx-1]
    st.text(scene["narration"])
    st.text(scene["prompt"])
    if job.ready(scene):
        st.image(str(job.root / scene["image"]), width=240)
        if scene.get("usage"):
            st.caption(str(scene["usage"]))
    upload = st.file_uploader(tr("ci.manual"), type=["png", "jpeg", "jpg", "webp"],
                              key=f"manual_{key}_{idx}")
    if upload and st.button(tr("ci.replace")):
        with _lock:
            if not _active:
                with job.exclusive():
                    job.publish(scene, upload.getvalue(), "manual")
        st.rerun()
    blocked = len(job.scenes) > settings.max_images
    if blocked:
        st.warning(tr("ci.limit"))
    # A lost running job may already have used quota. Require individual approval.
    review = any(job.scenes[i-1].get("original") or job.scenes[i-1].get("rejected")
                 or job.scenes[i-1]["status"] == "running"
                 for i in pending)
    if review:
        st.warning(tr("ci.review"))
    submit = st.button(tr("ci.generate") + f" ({len(pending)})", type="primary",
                       disabled=blocked or not pending or review, key="generate_"+key)
    single = st.button(tr("ci.regen") + f" #{idx} (1)", disabled=blocked, key=f"regen_{key}_{idx}")
    if single or submit:
        with _lock:
            if not _active:
                fresh = ImageJob.load(key)
                if fresh.plan != plan:
                    st.warning(tr("ci.review"))
                    return
                _active = Submission(core, fresh, [idx] if single else pending, single, settings.timeout_s)
                _active.thread.start()
        st.rerun()
    if st.button(tr("ci.render"), disabled=bool(pending), key="render_"+key):
        bar = st.progress(0)
        with _lock:
            if not _active:
                with job.exclusive():
                    result = run_async(job.render(core, lambda e: bar.progress(min(1., float(e.progress)))))
                st.video(result.video_path)
                st.text(result.video_path)
