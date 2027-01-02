#!/usr/bin/env python3
"""Build the Windows x64 portable ZIP from a clean Git revision."""
import argparse
import base64
import csv
import struct
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import ssl
import stat
import subprocess
import sys
import sysconfig
import tempfile
import tomllib
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, build_opener
import zipfile

import yaml
from templates import first_run

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONFIG = HERE / "config/build_config.yaml"
# Local evaluation only. Neither value is a Google-published SHA-256.
LOCAL_ARCHIVE = "839500db9e1b0865961ce8b05134ba3d3d71b82be5dec236d6c87ecd93e082cd"
LOCAL_TREE = "b293b5700ae5fc1bed45963fe7b59c904335a88304a522a1f9ba7ff51156e376"
APP = "Pixelle-Video"
ZIP_ROOT = "Pixelle"


def zip_member(path):
    name = ZIP_ROOT + "/" + path.as_posix()
    # Leave room for a 100-character extraction directory under legacy MAX_PATH.
    require(len(name.encode("utf-16-le")) // 2 <= 158, f"Portable path too long: {name}")
    return name


def dependency_ignore(target):
    # Only remove known third-party TLS test suites. Preserve runtime CA bundles.
    suites = {target / "tornado", target / "future/backports"}

    def ignore(directory, names):
        return [n for n in names if n == "__pycache__" or n.endswith(".pyc")
                or (Path(directory) == target / "imageio_ffmpeg/binaries" and n.lower().endswith(".exe"))
                or (Path(directory) in suites and n == "test")
                or (Path(directory) == target and n.lower() in ("bin", "scripts", ".lock"))]
    return ignore


SOURCES = {
    "python": "www.python.org", "ffmpeg": "github.com", "playwright": "storage.googleapis.com"
}
FIXED = {"LICENSE", "NOTICE", "pyproject.toml", "config.example.yaml",
         "docs/FAQ.md", "docs/FAQ_CN.md"}
RUNTIME = {"api": {".py"}, "pixelle_video": {".py"}, "web": {".py"},
           "web/i18n/locales": {".json"}, "templates": {".html", ".svg"},
           "workflows": {".json"}}
SECRET = re.compile(
    rb"(?i)(?:\bsk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{15,}|github_pat_|AIza[\w-]{25,}|"
    rb"AKIA[A-Z0-9]{16}|BEGIN [A-Z ]*PRIVATE KEY|[a-z]:[\\/]+Users[\\/]|https?://[^/\s]+@)"
)
SECRET_FIELD = re.compile(
    rb"""(?i)["']?(?:\w*_)?(?:api_key|access_key|secret_key|password|access_token|refresh_token)["']?"""
    rb"""\s*[:=]\s*["'][^"'\r\n]{8,}["']"""
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def relative(name):
    """Validate before joining. Windows also recognizes backslashes, drives and ADS."""
    name = name.replace("\\", "/")
    parts = name.split("/")
    require(not PureWindowsPath(name).drive and all(
        part and part not in (".", "..") and part == part.rstrip(" .")
        and ":" not in part and not os.path.isreserved(part) for part in parts
    ), "Unsafe archive path")
    return PurePosixPath(name)


def allowed(name):
    try:
        path = relative(name)
    except ValueError:
        return False
    if str(path) in FIXED:
        return True
    if any(p.startswith(".") or p.casefold() in {
            "tests", "__pycache__", "output", "temp", "cache", "logs", "node_modules",
            "credentials", "secrets", "venv", "data", "backup"} for p in path.parts):
        return False
    if re.search(r"(?i)^(secrets?|tokens?|credentials?|auth|private)\.", path.name):
        return False
    return not path.name.startswith(("test_", "verify_")) and any(
        path.is_relative_to(folder) and path.suffix in suffixes for folder, suffixes in RUNTIME.items()
    )


def distribution_bytes(name, data):
    # Never ship the upstream DashScope upload default. Leave the checkout alone.
    if name == "pixelle_video/services/api_services/image_processor.py":
        data = re.sub(rb'(?m)^([ \t]*api_key: str = )"sk-[\w-]{16,}"(,)', rb'\1""\2', data)
    if name.endswith((".py", ".json", ".yaml", ".html", ".md", ".svg")):
        # Translation keys describe labels such as "Get API key", not configuration.
        field = not name.startswith("web/i18n/locales/") and SECRET_FIELD.search(data)
        require(not SECRET.search(data) and not field, f"Review possible credential or personal path in {name}")
    return data


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_hash(path, expected):
    require(not path.is_symlink() and path.is_file() and sha256(path) == expected,
            f"SHA256 mismatch or unsafe cache entry: {path.name}")


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require(urlsplit(newurl).scheme == "https", "Refusing insecure redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_pin(name, spec):
    if name == "playwright":
        require(re.fullmatch(r"[0-9]+", spec["revision"]), "Invalid Playwright revision")
    require(re.fullmatch(r"\d+(?:\.\d+)+", spec["version"]), "Invalid version")
    pin = spec.get("sha256") or ""
    require(isinstance(pin, str) and re.fullmatch("[a-f0-9]{64}", pin) and len(set(pin)) > 1,
            f"Missing or invalid {name} SHA256. Supply a verified pin before building.")
    url = urlsplit(spec["download_url"])
    require(url.scheme == "https" and url.netloc == SOURCES[name] and url.path.endswith(".zip")
            and not url.query and not url.fragment, f"Invalid {name} archive URL")
    require(spec.get("browser_version", spec["version"]) in url.path
            and not re.search("latest|master", url.path, re.I), "Require versioned archive URL")
    return pin


def unpack(archive, target):
    """Only extract regular files under a fresh directory, never links."""
    target.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            path = target / relative(member.filename.rstrip("/"))
            require(not stat.S_ISLNK(member.external_attr >> 16), "Symlink in runtime archive")
            if not member.is_dir():
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(member) as src, path.open("xb") as dst:
                    shutil.copyfileobj(src, dst)


MS_RUNTIME = re.compile(r"(?:msvcp140(?:-[0-9a-f]{32})?|vcruntime140(?:_1)?|mfc140u)\.dll", re.I)


def system_runtime(root):
    """Only operate on copies from the pinned embedded runtime and locked wheels."""
    with (HERE / "binary-assets.csv").open(encoding="utf-8-sig") as inventory:
        pins = {n: h for n, _, h in csv.reader(inventory)}
    changes = {}
    site = site_packages(root)
    for path in (root / "python").rglob("*"):
        if path.suffix.lower() not in {".dll", ".pyd"}:
            continue
        name = zip_member(path.relative_to(root))
        if MS_RUNTIME.fullmatch(path.name):
            check_hash(path, pins[name])
            path.unlink()
            changes[path] = None
            continue
        if not path.is_relative_to(site) or path.relative_to(site).parts[0] not in {"numpy", "pandas", "pyarrow"}:
            continue
        data = path.read_bytes()
        matches = re.findall(rb"msvcp140-[0-9a-f]{32}\.dll\x00", data, re.I)
        if not matches:
            continue
        # Reviewed unsigned wheel binaries only. Restore the original DLL name
        # in its existing slot. Never shift offsets or modify a signed image.
        check_hash(path, pins[name])
        pe = struct.unpack_from("<I", data, 60)[0]
        require(len(matches) == 1 and data[pe:pe+6] == b"PE\0\0d\x86"
                and data[pe+24:pe+26] == b"\x0b\x02" and data[pe+168:pe+176] == bytes(8),
                f"Unexpected or signed PE: {name}")
        fixed = data.replace(matches[0], b"MSVCP140.dll".ljust(len(matches[0]), b"\0"))
        path.write_bytes(fixed)
        changes[path] = fixed
    require(len(changes) == 36 and list(changes.values()).count(None) == 6,
            "Recheck MSVC dependencies against the pinned wheel inventory")
    for package in ("numpy", "pandas", "pyarrow", "pywin32"):
        record, = site.glob(package + "-*.dist-info/RECORD")
        with record.open(encoding="utf8", newline="") as stream:
            rows = list(csv.reader(stream))
        with record.open("w", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream)
            for row in rows:
                file = site / row[0]
                if file in changes:
                    data = changes[file]
                    if data is None:
                        continue
                    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
                    row[1:] = ["sha256=" + digest, str(len(data))]
                writer.writerow(row)


def site_packages(root):
    return root / "python/Lib/site-packages"


def notice_files():
    """Explicit release inputs only. Never copy the entire notices directory."""
    pins = json.loads((HERE / "notices.json").read_text(encoding="utf8"))
    result = {"THIRD-PARTY-NOTICES.md": sha256(HERE / "THIRD-PARTY-NOTICES.md")}
    require(pins["files"], "Empty license manifest")
    for name, expected in pins["files"].items():
        require(relative(name).as_posix() == name and "/" not in name and name.endswith(".txt"),
                "Unsafe notice filename")
        result["notices/" + name] = expected
    return result


def check_notice_versions(root, config):
    pins = json.loads((HERE / "notices.json").read_text(encoding="utf8"))
    installed = {dist.name.lower().replace("_", "-"): dist.version
                 for dist in importlib.metadata.distributions(path=[str(site_packages(root))])}
    require(config["python"]["version"] == pins["python"], "Review Python runtime notices")
    for name, version in pins["packages"].items():
        require(installed.get(name) == version, f"Review third-party notices for {name}")


def browser_dir(root, spec):
    return root / "tools/playwright" / ("chromium_headless_shell-" + spec["revision"])


def browser_exe(root, spec):
    return browser_dir(root, spec) / "chrome-headless-shell-win64/chrome-headless-shell.exe"


def check_local_browser(folder, expected=LOCAL_TREE):
    records = [sha256(p) + "  " + p.relative_to(folder).as_posix() + "\n"
               for p in folder.rglob("*") if p.is_file()]
    fingerprint = hashlib.sha256("".join(sorted(records)).encode()).hexdigest()
    require(len(records) == 290 and fingerprint == expected,
            "Browser does not match the previously installed Playwright revision")


def reviewed_browser(spec):
    """Bind the reviewed file and tree to this exact distribution, never a first-use observation."""
    record = json.loads((HERE / "config/browser-pin.json").read_text(encoding="utf8"))
    require(record["platform"] == "win64" and record["policy"] == "maintainer-verified"
            and all(spec[key] == record[key] for key in
                    ("version", "revision", "browser_version", "download_url", "bytes"))
            and record["generation"] == "1768364909668034"
            and record["tree"] == LOCAL_TREE and record["sha256"] == LOCAL_ARCHIVE,
            "Browser differs from reviewed Windows x64 evidence")
    return record


def runtime_env(root):
    # The build smoke test must not see the developer's browser cache, Python or FFmpeg.
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "SYSTEMDRIVE"}}
    tools = root / "tools"
    env.update(PIXELLE_VIDEO_ROOT=str(root / APP), PLAYWRIGHT_BROWSERS_PATH=str(tools / "playwright"),
               FFMPEG_BINARY=str(tools / "ffmpeg/bin/ffmpeg.exe"),
               IMAGEIO_FFMPEG_EXE=str(tools / "ffmpeg/bin/ffmpeg.exe"),
               PATH=os.pathsep.join(map(str, [root / "python", tools / "ffmpeg/bin",
                                              Path(os.environ.get("SYSTEMROOT", "C:/Windows")) / "System32"])))
    return env


def dependency_commands(uv, requirements, target, version, cache_dir):
    common = ["--no-config", "--no-python-downloads"]
    return (
        [uv, "export", "--locked", "--no-dev", "--no-emit-project", "--no-header",
         "--no-annotate", "--format", "requirements-txt", "--output-file", str(requirements), *common],
        [uv, "pip", "install", "--python", sys.executable, "--target", str(target),
         "--python-platform", "x86_64-pc-windows-msvc", "--python-version", version,
         "--require-hashes", "--require-build-hashes", "--build-constraints",
         str(HERE / "config/build-constraints.txt"), "--link-mode", "copy", "--strict",
         "--cache-dir", str(cache_dir / "uv"), "-r", str(requirements), *common],
    )


def check_encoders(output):
    for kind, encoder in ((b"V", b"libx264"), (b"A", b"aac")):
        require(re.search(rb"(?m)^[ \t]*" + kind + rb"\S{5}\s+" + encoder + rb"\s", output),
                f"Missing encoder {encoder.decode()}")


class WindowsPackageBuilder:
    def __init__(self, config_path=CONFIG, output_dir=None, browser_sha256=None, *,
                 local_browser_tofu=False, beta_candidate=False, final_beta=False):
        self.final_beta = final_beta
        beta_candidate = beta_candidate or final_beta
        self.config = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
        self.beta_candidate = beta_candidate
        if beta_candidate:
            require(not local_browser_tofu and not browser_sha256 and Path(config_path).resolve() == CONFIG
                    and not self.config["playwright"].get("sha256"), "Beta requires the reviewed browser pin")
            self.config["playwright"]["sha256"] = reviewed_browser(self.config["playwright"])["sha256"]
        self.local_browser_tofu = local_browser_tofu
        if local_browser_tofu:
            require(not browser_sha256 and not self.config["playwright"].get("sha256"),
                    "Local testing cannot override a verified pin")
            self.config["playwright"]["sha256"] = LOCAL_ARCHIVE
        if browser_sha256:
            self.config["playwright"]["sha256"] = browser_sha256.lower()
        self.output_dir = Path(output_dir or ROOT / self.config["build"]["output_dir"]).resolve()
        self.cache_dir = ROOT / self.config["cache"]["cache_dir"]
        self.version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        package = self.config["package"]
        self.distribution_version = package["beta_version"] if beta_candidate else self.version
        self.package_name = f"{package['name']}-v{self.distribution_version}-{package['architecture']}"
        if local_browser_tofu:
            self.package_name += "-local-test"
        require(re.fullmatch(r"[\w.-]+", self.package_name), "Invalid package name")

    def download_file(self, name):
        spec = self.config[name]
        pin = check_pin(name, spec)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        target = self.cache_dir / f"{name}-{pin}.zip"
        if not target.exists():
            opener = build_opener(SecureRedirect(), HTTPSHandler(context=ssl.create_default_context()))
            with tempfile.TemporaryDirectory(dir=self.cache_dir) as temp:
                partial = Path(temp) / "download"
                with opener.open(spec["download_url"], timeout=120) as response, partial.open("xb") as f:
                    require(response.status == 200, "Incomplete archive download")
                    shutil.copyfileobj(response, f, length=1024 * 1024)
                check_hash(partial, pin)
                partial.rename(target)
        check_hash(target, pin)
        return target

    def prepare_python_environment(self):
        target = self.build_dir / "python"
        unpack(self.download_file("python"), target)
        tag = "".join(self.config["python"]["version"].split(".")[:2])
        pth = target / f"python{tag}._pth"
        require(pth.is_file() and (target / f"python{tag}.zip").is_file(), "Wrong Python archive")
        pth.write_text(f"python{tag}.zip\n.\nLib\\site-packages\n..\\{APP}\nimport site\n", encoding="ascii")

    def extract_ffmpeg(self):
        # Keep the entire pinned distribution, including its LICENSE, README and docs.
        target = self.build_dir / "tools/ffmpeg"
        temp = self.work / "ffmpeg"
        unpack(self.download_file("ffmpeg"), temp)
        folders = list(temp.glob("*/bin/ffmpeg.exe"))
        require(len(folders) == 1, "Unexpected FFmpeg archive")
        folders[0].parents[1].rename(target)
        require(any(target.glob("LICENSE*")), "Missing FFmpeg license")

    def install_dependencies(self):
        requirements = self.work / "requirements.txt"
        target = self.work / "wheels"
        export, install = dependency_commands(self.uv, requirements, target,
                                              self.config["python"]["version"], self.cache_dir)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("UV_", "PIP_", "PYTHON"))
               and k.upper() not in ("VIRTUAL_ENV", "CONDA_PREFIX")}
        subprocess.run(export, cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
        content = requirements.read_text(encoding="utf-8")
        require("--hash=sha256:" in content and not re.search(r"(?mi)^(?:-e |pixelle-video\b)|file://", content),
                "Expected hash-locked production packages without local references")
        subprocess.run(install, cwd=self.work, env=env, check=True)
        # Generated console launchers contain build-machine interpreter paths.
        shutil.copytree(target, site_packages(self.build_dir), ignore=dependency_ignore(target), symlinks=True)

    def install_browser(self):
        spec = self.config["playwright"]
        driver = site_packages(self.build_dir) / "playwright/driver/package/browsers.json"
        browsers = json.loads(driver.read_text(encoding="utf-8"))["browsers"]
        require(any(b["name"] == "chromium-headless-shell" and b["revision"] == spec["revision"]
                    and b["browserVersion"] == spec["browser_version"] for b in browsers),
                "Headless Shell does not match Playwright")
        unpack(self.download_file("playwright"), browser_dir(self.build_dir, spec))
        if self.local_browser_tofu or self.beta_candidate:
            expected = reviewed_browser(spec)["tree"] if self.beta_candidate else LOCAL_TREE
            check_local_browser(browser_dir(self.build_dir, spec), expected)

    def copy_project_files(self, target_dir):
        # Only committed blobs. Never read ignored paths, checkout credentials or local symlinks.
        roots = sorted(set(FIXED) | set(RUNTIME))
        data = subprocess.check_output(["git", "archive", "--format=zip", "HEAD", "--", *roots], cwd=ROOT)
        files = {}
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for item in archive.infolist():
                if item.is_dir() or not allowed(item.filename):
                    continue
                require(not stat.S_ISLNK(item.external_attr >> 16), "Linked project file")
                name = item.filename
                dest = target_dir / relative(name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                payload = distribution_bytes(name, archive.read(item))
                with dest.open("xb") as f:
                    f.write(payload)
                files[name] = hashlib.sha256(payload).hexdigest()
        require(FIXED <= files.keys(), "Missing runtime or attribution files")
        return files

    def generate_launcher_scripts(self):
        (self.build_dir / "notices").mkdir()
        license_path = self.build_dir / "python/LICENSE.txt"
        if license_path.exists():
            license_text = license_path.read_bytes().decode().replace("\r", "")
            start = license_text.index("Additional Conditions for this Windows binary build")
            end = license_text.index("file, or by other licenses as marked.", start)
            (self.build_dir / "Windows-terms.txt").write_text(
                license_text[start:license_text.index("\n", end)] + "\n", encoding="ascii")
        for name, digest in notice_files().items():
            check_hash(HERE / name, digest)
            shutil.copyfile(HERE / name, self.build_dir / name)
        shutil.copyfile(HERE / "templates/first_run.py", self.build_dir / "first_run.py")
        for name in ("start.bat", "README.txt"):
            content = (HERE / "templates" / name).read_text(encoding="utf-8")
            if self.local_browser_tofu and name == "README.txt":
                content = ("LOCAL TEST ONLY - DO NOT DISTRIBUTE\n"
                           "Chrome archive SHA256 is a local trust-on-first-use pin, not independently published.\n"
                           f"{LOCAL_ARCHIVE}\n\n" + content)
            content = content.replace("{DISTRIBUTION}", self.distribution_version).replace(
                "{STATUS}", "Windows Portable Beta - clean Windows VM testing pending" if self.final_beta else "INTERNAL BETA CANDIDATE - NOT APPROVED FOR DISTRIBUTION"
                if self.beta_candidate else "DEVELOPMENT BUILD - DO NOT DISTRIBUTE")
            content = content.replace("{VERSION}", self.version).replace(
                "{BROWSER_REVISION}", self.config["playwright"]["revision"])
            (self.build_dir / name).write_text(content, encoding="utf-8", newline="\r\n")

    def write_runtime_manifest(self):
        specs = {}
        for name in ("ffmpeg", "playwright"):
            source = self.config[name]
            folder = self.build_dir / "tools" / name
            spec = dict(source, tree=first_run.fingerprint(folder),
                        expanded=sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()))
            require(self.download_file(name).stat().st_size == source["bytes"], "Unexpected archive size")
            specs[name] = spec
        manifest = self.build_dir / "runtime.json"
        manifest.write_text(json.dumps(specs, indent=2), encoding="utf8")
        script = self.build_dir / "first_run.py"
        script.write_text(script.read_text(encoding="utf8").replace("{MANIFEST_SHA256}", sha256(manifest)),
                          encoding="utf8")

    def validate(self, manifest):
        root = self.build_dir
        notices = notice_files()
        for name, digest in notices.items():
            check_hash(root / name, digest)
        for path in (root / "python/python.exe", root / "python/LICENSE.txt",
                     root / "tools/ffmpeg/bin/ffmpeg.exe", root / "tools/ffmpeg/bin/ffprobe.exe",
                     browser_exe(root, self.config["playwright"]),
                     browser_exe(root, self.config["playwright"]).with_name("LICENSE.headless_shell"),
                     root / APP / "web/app.py", root / APP / "pixelle_video/__init__.py",
                     root / "README.txt", root / "Windows-terms.txt", root / "start.bat", root / "first_run.py"):
            require(path.is_file() and path.stat().st_size, f"Missing required file: {path.name}")
        seen = set()
        for path in root.rglob("*"):
            require(not path.is_symlink() and not path.is_junction(), "Link in staging")
            if path.is_dir():
                continue
            rel = path.relative_to(root)
            zip_member(rel)
            require(rel.parts[0] != "python" or not MS_RUNTIME.fullmatch(path.name), "Unexpected Microsoft DLL")
            if rel.as_posix() in notices:
                continue
            require(rel.parts[0] in {APP, "tools", "python", "start.bat", "README.txt", "first_run.py", "runtime.json", "Windows-terms.txt"},
                    "Unexpected staging entry")
            if rel.parts[0] == "python" and path.suffix.lower() == ".exe":
                require(not path.name.lower().startswith(("ffmpeg", "ffprobe", "ffplay", "chrome")),
                        "Unexpected bundled external executable")
            if rel.parts[0] == APP:
                name = path.relative_to(root / APP).as_posix()
                require(name in manifest and allowed(name) and sha256(path) == manifest[name],
                        f"Unexpected or changed project file: {name}")
                seen.add(name)
            else:
                require(path.name.lower() not in {"config.yaml", "auth.json", "credentials.json",
                        "codex.exe", "agy.exe", "copilot.exe", "direct_url.json", "pyvenv.cfg"}
                        and not path.name.startswith((".env", "_editable"))
                        and path.suffix.lower() not in (".pyc", ".log", ".tmp", ".bak", ".key")
                        and not {".git", ".venv", "__pycache__"}.intersection(rel.parts),
                        f"Unexpected runtime file: {path.name}")
                if path.suffix.lower() == ".pem":
                    require(b"PRIVATE KEY-----" not in path.read_bytes(), f"Private key in {path.name}")
                if path.suffix.lower() in {".pth", "._pth", ".egg-link"}:
                    lines = path.read_text(encoding="utf-8").splitlines()
                    for line in lines:
                        if not line or line.startswith(("#", "import ")):
                            continue
                        require(not PureWindowsPath(line).drive and not line.startswith(("/", "\\"))
                                and (path.parent / line).resolve().is_relative_to(root),
                                f"External Python path in {path.name}")
                if path.suffix.lower() in {".pth", "._pth", ".py", ".json", ".bat", ".cfg", ".txt", ".egg-link"}:
                    data = path.read_bytes().lower().replace(b"\\", b"/")
                    for parent in (ROOT, self.work):
                        require(parent.as_posix().lower().encode() not in data, f"Build path in {path.name}")
        require(seen == manifest.keys(), "Missing staged project files")

    def smoke_test(self):
        root = self.build_dir
        env = runtime_env(root)
        for tool in ("ffmpeg", "ffprobe"):
            exe = root / "tools/ffmpeg/bin" / (tool + ".exe")
            result = subprocess.run([exe, "-version"], env=env, cwd=root, check=True,
                                    capture_output=True, timeout=30)
            require(result.stdout.startswith(f"{tool} version {self.config['ffmpeg']['version']}".encode()),
                    f"Wrong {tool} version")
        encoders = subprocess.run([root / "tools/ffmpeg/bin/ffmpeg.exe", "-hide_banner", "-encoders"],
                                  cwd=root, env=env, capture_output=True, check=True, timeout=30).stdout
        check_encoders(encoders)
        subprocess.run([root / "python/python.exe", "-B", "-X", "utf8", "-c",
                        (HERE / "smoke.py").read_text(encoding="utf-8"),
                        self.config["python"]["version"], self.config["playwright"]["version"]],
                       cwd=root / APP, env=env, timeout=150, check=True)

    def create_zip_package(self):
        # Publish only complete archives. On Windows rename never replaces an existing destination.
        archive = self.work / (self.package_name + ".zip")
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
            for file in sorted(self.build_dir.rglob("*")):
                if file.relative_to(self.build_dir).parts[0] != "tools" and file.is_file():
                    z.write(file, zip_member(file.relative_to(self.build_dir)))
        digest = sha256(archive)
        checksum = archive.with_suffix(".zip.sha256")
        checksum.write_text(f"{digest}  {archive.name}\n", encoding="ascii")
        archive.rename(self.output_dir / archive.name)
        checksum.rename(self.output_dir / checksum.name)
        print(f"Created {archive.name}  SHA256 {digest}")

    def preflight(self):
        if self.local_browser_tofu:
            print("LOCAL TEST ONLY: using locally observed Chrome ZIP digest and pre-existing browser file hashes.")
        if self.beta_candidate:
            spec = self.config["playwright"]
            require(spec["sha256"] == reviewed_browser(spec)["sha256"], "Unreviewed browser SHA256")
        else:
            require(self.local_browser_tofu or self.config["playwright"].get("sha256") != LOCAL_ARCHIVE,
                    "The local TOFU pin is not a release credential")
        for name in SOURCES:
            check_pin(name, self.config[name])
        version = self.config["python"]["version"]
        require(sysconfig.get_platform() == "win-amd64" and sys.implementation.name == "cpython"
                and version.split(".")[:2] == list(map(str, sys.version_info[:2]))
                and not sysconfig.get_config_var("Py_GIL_DISABLED"),
                "Use a standard Windows x64 CPython matching the target major/minor.")
        self.uv = shutil.which("uv.exe")
        require(self.uv and shutil.which("git.exe"), "Install Git and uv on the build host.")
        subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "uv.lock", *sorted(FIXED), *sorted(RUNTIME)],
                       cwd=ROOT, check=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        for suffix in (".zip", ".zip.sha256"):
            require(not (self.output_dir / (self.package_name + suffix)).exists(),
                    "Output already exists. Select an empty --output directory.")

    def build(self):
        self.preflight()
        # Only this unique, newly allocated workspace is eligible for cleanup.
        # Keep the build path short even when the release output directory is deep.
        work_parent = HERE / "dist" if self.beta_candidate else self.output_dir
        work_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pv-", dir=work_parent) as temp:
            self.work = Path(temp)
            self.build_dir = self.work / "stage"
            self.build_dir.mkdir()
            manifest = self.copy_project_files(self.build_dir / APP)
            self.prepare_python_environment()
            self.install_dependencies()
            system_runtime(self.build_dir)
            check_notice_versions(self.build_dir, self.config)
            (self.build_dir / "tools").mkdir()
            self.extract_ffmpeg()
            self.install_browser()
            self.generate_launcher_scripts()
            self.write_runtime_manifest()
            self.validate(manifest)
            moved = self.work / "Relocated package"
            self.build_dir.rename(moved)
            self.build_dir = moved
            self.smoke_test()
            self.validate(manifest)
            self.create_zip_package()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output", type=Path)
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument("--final-beta", action="store_true", help="Reviewed Beta with external system VC++ runtime")
    policy.add_argument("--beta-candidate", action="store_true",
                        help="Internal Beta candidate with the reviewed Windows x64 browser pin")
    policy.add_argument("--browser-sha256", help="Independently verified Chrome Headless Shell ZIP digest")
    policy.add_argument("--local-browser-tofu", action="store_true",
                        help="Local testing only with previously compared Chrome 145.0.7632.6 ZIP and file manifest")
    args = parser.parse_args()
    WindowsPackageBuilder(args.config, args.output, args.browser_sha256,
                          local_browser_tofu=args.local_browser_tofu, beta_candidate=args.beta_candidate, final_beta=args.final_beta).build()


if __name__ == "__main__":
    main()
