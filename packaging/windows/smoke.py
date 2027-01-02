"""Executed only by the builder inside the relocated embedded runtime (-c)."""
import importlib
import importlib.metadata
import io
import os
from pathlib import Path
import platform
import shutil
import sys


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def main():
    root = Path(sys.executable).resolve().parents[1]
    app = root / "Pixelle-Video"
    check(platform.python_version() == sys.argv[1] and sys.maxsize > 2**32, "Wrong Python runtime")
    check(sys.flags.isolated and all(p and Path(p).resolve().is_relative_to(root) for p in sys.path),
          "Python import path escapes the package")
    check(Path.cwd() == app and Path(os.environ["PIXELLE_VIDEO_ROOT"]) == app, "Incorrect app root")
    for tool in ("ffmpeg.exe", "ffprobe.exe"):
        check(Path(shutil.which(tool) or "").resolve() == root / "tools/ffmpeg/bin" / tool,
              f"Cannot find portable {tool}")
    for module in (
        "fastmcp", "pydantic", "loguru", "yaml", "edge_tts", "certifi", "ffmpeg", "httpx",
        "PIL.Image", "streamlit", "openai", "fastapi", "uvicorn", "python_multipart", "comfykit",
        "bs4", "moviepy.editor", "playwright.sync_api", "dashscope", "requests", "jwt", "numpy", "pandas", "pyarrow", "ssl",
        "pixelle_video", "pixelle_video.services.frame_html", "pixelle_video.services.codex_image",
        "pixelle_video.services.llm_providers.cli_install", "web.components.settings",
    ):
        path = Path(importlib.import_module(module).__file__).resolve()
        check(path.is_relative_to(root), f"External module: {module}")
    check(importlib.metadata.version("playwright") == sys.argv[2], "Wrong Playwright version")
    import imageio_ffmpeg
    import moviepy.config
    from pixelle_video.services.video import check_ffmpeg
    from pixelle_video.utils.os_util import list_resource_files

    check_ffmpeg()
    for executable in (imageio_ffmpeg.get_ffmpeg_exe(), moviepy.config.FFMPEG_BINARY):
        check(Path(executable).resolve() == root / "tools/ffmpeg/bin/ffmpeg.exe", "Wrong media executable")
    check(not list_resource_files("bgm"), "Expected no bundled music")
    from PIL import Image
    from playwright.sync_api import sync_playwright

    check(Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]) == root / "tools/playwright",
          "Incorrect packaged browser directory")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 320, "height": 180})
            page.set_content('<body style="background:#2468ac;color:white">Pixelle-Video</body>')
            with Image.open(io.BytesIO(page.screenshot(type="png"))) as image:
                image.load()
                check(image.size == (320, 180) and image.getpixel((160, 90))[:3] == (36, 104, 172),
                      "Unexpected HTML screenshot")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
