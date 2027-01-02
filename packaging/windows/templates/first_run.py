"""Windows portable setup. Run only with the extracted embedded Python."""
from contextlib import contextmanager
import hashlib
import http.client
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler, Request
import zipfile


class SetupError(Exception):
    pass


def check(ok, message):
    if not ok:
        raise SetupError(message)


def safe(path):
    check(not path.is_symlink() and not path.is_junction(), "Unexpected link in setup files.")
    if path.is_file():
        check(path.stat().st_nlink == 1, "Unexpected linked file.")
    return path


def digest(path):
    with safe(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fingerprint(folder):
    records = []
    for file in safe(folder).rglob("*"):
        safe(file)
        if file.is_file():
            name = file.relative_to(folder).as_posix()
            if file.name != "DEPENDENCIES_VALIDATED":  # Playwright writes this after launch.
                records.append(digest(file) + "  " + name + "\n")
    return hashlib.sha256("".join(sorted(records)).encode()).hexdigest()


def valid(folder, spec):
    return safe(folder).is_dir() and fingerprint(folder) == spec["tree"]


def trusted(url):
    parts = urlsplit(url)
    check(parts.scheme == "https" and parts.netloc in {
        "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
        "storage.googleapis.com"}, "Untrusted download location.")


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        trusted(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def transfer(spec, part, opener, offset):
    size = spec["bytes"]
    headers = {"Range": f"bytes={offset}-"} if offset else {}
    try:
        response = opener.open(Request(spec["download_url"], headers=headers), timeout=90)
    except HTTPError as exc:
        exc.close()
        if offset and exc.code == 416:
            return False
        raise
    with response:
        if response.status == 200:
            offset = 0
        elif response.status == 206 and offset:
            if response.headers.get("Content-Range") != f"bytes {offset}-{size-1}/{size}":
                return False
        else:
            raise SetupError("Unexpected download response.")
        check(response.headers.get("Content-Length", str(size-offset)) == str(size-offset),
              "Unexpected download size.")
        done = offset
        with safe(part).open("ab" if offset else "wb") as stream:
            while chunk := response.read(1024 * 1024):
                done += len(chunk)
                check(done <= size, "Download exceeds expected size.")
                stream.write(chunk)
                print(f"\r  {done/1e6:.1f} / {size/1e6:.1f} MB", end="", flush=True)
        print()
        check(done == size, "Download interrupted. Run start.bat again to resume.")
    return True


def download(spec, part):
    trusted(spec["download_url"])
    size = spec["bytes"]
    offset = safe(part).stat().st_size if part.exists() else 0
    if offset == size and digest(part) == spec["sha256"]:
        return
    if offset >= size:
        offset = 0
    opener = build_opener(Redirects(), HTTPSHandler(context=ssl.create_default_context()))
    if not transfer(spec, part, opener, offset):
        print("Resume unavailable. Restarting this download.")
        transfer(spec, part, opener, 0)
    if digest(part) != spec["sha256"]:
        part.unlink()
        raise SetupError("SHA256 mismatch. File rejected. Run start.bat again for a fresh download.")


def extract(archive, dest):
    with zipfile.ZipFile(archive) as z:
        for item in z.infolist():
            parts = item.filename.removesuffix("/").split("/")
            check(all(p and p not in (".", "..") and p.rstrip(" .") == p
                      and "\\" not in p and ":" not in p and not os.path.isreserved(p) for p in parts)
                  and not stat.S_ISLNK(item.external_attr >> 16)
                  and not (item.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                  "Unsafe runtime archive.")
            if not item.is_dir():
                path = dest.joinpath(*parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, path.open("xb") as out:
                    shutil.copyfileobj(src, out)


@contextmanager
def exclusive(cache):
    with safe(cache / "setup.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise SetupError("Setup already running. Wait for it to finish.") from exc
        yield  # Closing the handle releases the Windows byte-range lock.


def publish(staged, target):
    # Keep the previous directory, including any user-added files.
    backup = target.with_name(target.name + ".previous")
    if target.exists():
        check(not backup.exists(), "Previous backup exists. Move it outside tools before repair.")
        target.rename(backup)
    try:
        staged.rename(target)
    except BaseException:
        if backup.exists() and not target.exists():
            backup.rename(target)
        raise


def setup(root, specs):
    cache = safe(root / ".setup")
    cache.mkdir(exist_ok=True)
    with exclusive(cache):
        tools = safe(root / "tools")
        tools.mkdir(exist_ok=True)
        missing = []
        for name, spec in specs.items():
            target = safe(tools / name)
            backup = safe(tools / (name + ".previous"))
            if not target.exists() and backup.exists():
                backup.rename(target)
            if not valid(target, spec):
                missing.append((target, spec))
        if not missing:
            return
        print("Pixelle needs the following local tools for video rendering:")
        for _, spec in missing:
            print(f"  {spec['label']} from {urlsplit(spec['download_url']).hostname} ({spec['bytes']/1e6:.1f} MB)")
        total = sum(s["bytes"] for _, s in missing)
        check(shutil.disk_usage(root).free >= total + sum(s["expanded"] for _, s in missing),
              "Insufficient disk space. Free at least 1 GB and try again.")
        answer = input(f"Download up to {total/1e6:.1f} MB and install here? [y/N] ")
        check(answer.strip().lower() in ("y", "yes"), "Setup cancelled. Run start.bat when ready.")
        for target, spec in missing:
            print("Preparing", spec["label"])
            part = cache / (spec["sha256"] + ".part")
            download(spec, part)
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                stage = Path(tmp) / "new"
                location = stage if target.name == "ffmpeg" else stage / ("chromium_headless_shell-" + spec["revision"])
                extract(part, location)
                if target.name == "ffmpeg":
                    folders = list(stage.glob("*/bin/ffmpeg.exe"))
                    check(len(folders) == 1, "Invalid FFmpeg layout.")
                    stage = folders[0].parents[1]
                check(valid(stage, spec), "Extracted files do not match the tested runtime.")
                publish(stage, target)
            part.unlink()
            print("Ready:", spec["label"])


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    try:
        data = safe(root / "runtime.json").read_bytes()
        check(hashlib.sha256(data).hexdigest() == "{MANIFEST_SHA256}", "Damaged runtime manifest. Extract again.")
        setup(root, json.loads(data))
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nSetup cancelled. Run start.bat to resume.")
    except (HTTPError, URLError, http.client.HTTPException, TimeoutError, ConnectionError):
        sys.exit("\nDownload failed. Check your connection, proxy and system clock. Run start.bat to resume.")
    except (OSError, zipfile.BadZipFile, ValueError, KeyError, SetupError) as exc:
        sys.exit(f"\nSetup failed: {exc}\nCheck disk space, write access and the extracted package.")
