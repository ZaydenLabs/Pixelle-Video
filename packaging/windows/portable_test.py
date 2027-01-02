"""Offline packaging regressions. No build, real download or executable launch."""
import hashlib
import io
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import patch
import zipfile

import build


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(TemporaryDirectory(prefix="Portable test "))).resolve()
        self.b = build.WindowsPackageBuilder(output_dir=self.temp)
        self.b.cache_dir = self.temp / "cache"
        self.b.work = self.temp
        self.root = self.b.build_dir = self.temp / "Package with spaces"
        self.root.mkdir()
        self.browser = self.b.config["playwright"]
        self.enterContext(patch.object(build, "build_opener", side_effect=AssertionError("network")))
        self.enterContext(patch.object(build.subprocess, "run", side_effect=AssertionError("process")))

    def test_notice_payload_in_zip(self):
        self.b.generate_launcher_scripts()
        self.b.work = self.temp / "work"
        self.b.work.mkdir()
        self.b.create_zip_package()
        with zipfile.ZipFile(self.temp / (self.b.package_name + ".zip")) as z:
            for name, digest in build.notice_files().items():
                self.assertEqual(hashlib.sha256(z.read(build.ZIP_ROOT + "/" + name)).hexdigest(), digest)
            self.assertIn("THIRD-PARTY-NOTICES.md", (self.root / "README.txt").read_text())
            self.assertNotIn(build.ZIP_ROOT + "/notices.json", z.namelist())

    def test_notice_tampering_stops_validation(self):
        self.b.generate_launcher_scripts()
        (self.root / "notices/loguru-0.7.3-LICENSE.txt").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.b.validate({})

    def test_notice_version_drift(self):
        with self.assertRaisesRegex(ValueError, "notices for loguru"):
            build.check_notice_versions(self.root, self.b.config)
        with self.assertRaisesRegex(ValueError, "Python runtime notices"):
            build.check_notice_versions(self.root, dict(self.b.config, python={"version": "wrong"}))

    def test_final_runtime_gate(self):
        builder = build.WindowsPackageBuilder(output_dir=self.temp, final_beta=True)
        builder.build_dir = self.root
        builder.generate_launcher_scripts()
        launcher = (self.root / "start.bat").read_text()
        self.assertLess(launcher.index("GetVersionInfo"), launcher.index('python.exe" -B'))
        self.assertIn("34404", launcher)
        self.assertIn("Windows-terms.txt", launcher)
        self.assertNotIn("NOT APPROVED", launcher)
        self.assertIn("https://aka.ms/vc14/vc_redist.x64.exe", launcher)

    def test_selective_runtime_exclusion(self):
        for name in ("MSVCP140.dll", "vcruntime140_1.dll", "mfc140u.dll",
                     "msvcp140-" + "a"*32 + ".dll"):
            self.assertTrue(build.MS_RUNTIME.fullmatch(name))
        for name in ("python314.dll", "libcrypto-3.dll", "arrow.dll", "mfc140custom.dll"):
            self.assertFalse(build.MS_RUNTIME.fullmatch(name))

    def test_reviewed_candidate(self):
        builder = build.WindowsPackageBuilder(output_dir=self.temp, beta_candidate=True)
        self.assertEqual(builder.version, "0.2.0")
        self.assertEqual(builder.package_name, "Pixelle-Video-Zayden-Labs-v0.2.0-beta.1-win64")
        self.assertFalse(builder.local_browser_tofu)
        self.assertEqual(builder.config["playwright"]["sha256"], build.reviewed_browser(self.browser)["sha256"])
        builder.build_dir = self.root
        builder.generate_launcher_scripts()
        for name in ("README.txt", "start.bat"):
            self.assertIn("NOT APPROVED FOR DISTRIBUTION", (self.root / name).read_text())

    def test_reviewed_candidate_rejects_overrides(self):
        for options in (dict(local_browser_tofu=True), dict(browser_sha256="01" * 32)):
            with self.assertRaises(ValueError):
                build.WindowsPackageBuilder(beta_candidate=True, **options)
        for key in ("revision", "browser_version", "version", "download_url", "bytes"):
            with self.assertRaises(ValueError):
                build.reviewed_browser(dict(self.browser, **{key: "changed"}))

    def test_browser_validation_marker_is_host_local(self):
        folder = build.browser_dir(self.root, self.browser)
        folder.mkdir(parents=True)
        (folder / "DEPENDENCIES_VALIDATED").touch()
        (folder / "LICENSE.headless_shell").touch()
        self.b.work = self.temp / "work"
        self.b.work.mkdir()
        self.b.create_zip_package()
        with zipfile.ZipFile(self.temp / (self.b.package_name + ".zip")) as archive:
            self.assertEqual(archive.namelist(), [])  # The entire tools tree stays external.

    def test_required_pins(self):
        for name in ("python", "ffmpeg"):
            self.assertEqual(len(build.check_pin(name, self.b.config[name])), 64)
        for pin in (None, "a" * 64, "incorrect"):
            with self.assertRaisesRegex(ValueError, "SHA256"):
                build.check_pin("playwright", dict(self.browser, sha256=pin))
        for url in ("http://github.com/9.1.zip", "https://evil.invalid/9.1.zip",
                    "https://github.com/latest/9.1.zip"):
            with self.assertRaises(ValueError):
                build.check_pin("ffmpeg", dict(self.b.config["ffmpeg"], download_url=url))
        with self.assertRaises(ValueError):
            build.SecureRedirect().redirect_request(None, None, 302, "", {}, "http://example.org")

    def test_local_browser_requires_opt_in_and_matching_files(self):
        self.assertFalse(self.b.local_browser_tofu)
        self.assertIsNone(self.browser["sha256"])
        with self.assertRaises(ValueError):
            build.WindowsPackageBuilder(browser_sha256=build.LOCAL_ARCHIVE, local_browser_tofu=True)
        local = build.WindowsPackageBuilder(local_browser_tofu=True)
        self.assertTrue(local.package_name.endswith("-local-test"))
        self.assertEqual(local.config["playwright"]["sha256"], build.LOCAL_ARCHIVE)
        local.build_dir = self.root
        local.generate_launcher_scripts()
        self.assertIn("DO NOT DISTRIBUTE", (self.root / "README.txt").read_text())
        with self.assertRaisesRegex(ValueError, "does not match"):
            build.check_local_browser(self.root)

    def test_cache_rechecked(self):
        data = b"test archive"
        pin = hashlib.sha256(data).hexdigest()
        self.b.config["python"]["sha256"] = pin
        self.b.cache_dir.mkdir()
        cached = self.b.cache_dir / ("python-" + pin + ".zip")
        cached.write_bytes(data)
        self.assertEqual(self.b.download_file("python"), cached)
        cached.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            self.b.download_file("python")
        self.assertEqual(cached.read_bytes(), b"changed")

    def test_bad_download_never_cached(self):
        response = io.BytesIO(b"corrupt")
        response.status = 200
        with patch.object(build, "build_opener") as opener:
            opener.return_value.open.return_value = response
            with self.assertRaisesRegex(ValueError, "SHA256"):
                self.b.download_file("python")
        self.assertEqual(list(self.b.cache_dir.iterdir()), [])

    def test_allowlist_windows_paths(self):
        for name in [r"web\app.py", "web/i18n/locales/en_US.json", r"workflows\selfhost\image.json",
                     "templates/1080x1920/image_zayden.html", "config.example.yaml", "docs/FAQ.md",
                     "LICENSE", "NOTICE"]:
            self.assertTrue(build.allowed(name), name)
        for name in [".git/config", ".venv/Lib/main.py", "output/scene.png", "config.yaml", "config.yaml.bak",
                     "resources/generated.png", "resources/example.png", "docs/images/1920x1080/image_default.jpg",
                     "docs/assets/zayden/scene-review.png", "tests/check.py",
                     r"api\.env.local", r"web\logs\script.py", "workflows/auth.json", "workflows/tokens.json",
                     "workflows/output/other.json", "data/user.mp4", "AGENT_PROVIDER_AUDIT.md",
                     "web/__pycache__/foo.py", "web/verify_agent.py", "web/test_config.py",
                     r"C:\web\app.py", r"\\host\share\file", r"api\..\web\app.py", "web/x:app.py"]:
            self.assertFalse(build.allowed(name), name)

    def test_no_credentials(self):
        name = "pixelle_video/services/api_services/image_processor.py"
        sample = b'  api_key: str = "sk-' + b"x" * 25 + b'",'
        self.assertEqual(build.distribution_bytes(name, sample), b'  api_key: str = "",')
        with self.assertRaises(ValueError):
            build.distribution_bytes("web/other.py", sample)
        with self.assertRaises(ValueError):
            build.distribution_bytes("workflows/job.json", b'{"api_key":"private-value"}')

    def test_tracked_selection_only(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            for name in build.FIXED | {"web/app.py", ".env", "config.yaml", "output/clip.mp4"}:
                z.writestr(name, b"test")
        with patch.object(build.subprocess, "check_output", return_value=data.getvalue()) as git:
            manifest = self.b.copy_project_files(self.root / build.APP)
        self.assertIn("HEAD", git.call_args.args[0])
        self.assertEqual(set(manifest), build.FIXED | {"web/app.py"})

    def test_zip_traversal(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr(r"..\bad.exe", b"test")
        with self.assertRaises(ValueError):
            build.unpack(data, self.temp / "unpack")
        self.assertFalse((self.temp / "bad.exe").exists())

    def test_locked_target(self):
        target = self.temp / "wheel target"
        export, install = build.dependency_commands("uv", self.temp / "requirements.txt", target,
                                                  "3.14.11", self.b.cache_dir)
        self.assertEqual(install[install.index("--cache-dir") + 1], str(self.b.cache_dir / "uv"))
        for option in ("--locked", "--no-dev", "--no-emit-project"):
            self.assertIn(option, export)
        self.assertNotIn("--no-hashes", export)
        for option, value in (("--target", str(target)), ("--python-version", "3.14.11"),
                              ("--python-platform", "x86_64-pc-windows-msvc"), ("--python", sys.executable)):
            self.assertEqual(install[install.index(option) + 1], value)
        for option in ("--strict", "--require-hashes", "--require-build-hashes", "--no-python-downloads"):
            self.assertIn(option, install)
        self.assertNotIn("-e", install)
        packages = tomllib.loads((build.ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]
        self.assertIn(self.browser["version"], [p["version"] for p in packages if p["name"] == "playwright"])

    def test_wrong_browser_stops_before_download(self):
        metadata = build.site_packages(self.root) / "playwright/driver/package/browsers.json"
        metadata.parent.mkdir(parents=True)
        metadata.write_text('{"browsers":[{"name":"chromium-headless-shell","revision":"1"}]}')
        with patch.object(self.b, "download_file") as download, self.assertRaisesRegex(ValueError, "Playwright"):
            self.b.install_browser()
        download.assert_not_called()

    def test_encoder_contract(self):
        video = b" V....D libx264     H.264 / AVC\r\n"
        audio = b" A....D aac          AAC\r\n"
        build.check_encoders(video + audio)
        for missing in (video, audio, video.replace(b"libx264", b"libx264rgb") + audio):
            with self.assertRaisesRegex(ValueError, "Missing encoder"):
                build.check_encoders(missing)

    def test_existing_output_refused(self):
        self.browser["sha256"] = hashlib.sha256(b"mock").hexdigest()
        output = self.temp / (self.b.package_name + ".zip")
        output.write_bytes(b"existing")
        with (patch.object(build.sysconfig, "get_platform", return_value="win-amd64"),
              patch.object(build.sysconfig, "get_config_var", return_value=False),
              patch.object(build.sys, "version_info", (3, 14)),
              patch.object(build.shutil, "which", return_value="mock"),
              patch.object(build.subprocess, "run"),
              self.assertRaisesRegex(ValueError, "Output already exists")):
            self.b.preflight()
        self.assertEqual(output.read_bytes(), b"existing")

    def test_embedded_paths(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("python314._pth", "placeholder")
            z.writestr("python314.zip", b"test")
        with patch.object(self.b, "download_file", return_value=data):
            self.b.prepare_python_environment()
        lines = (self.root / "python/python314._pth").read_text().splitlines()
        self.assertIn(r"Lib\site-packages", lines)
        self.assertIn(r"..\Pixelle-Video", lines)
        self.assertEqual(lines[-1], "import site")
        self.assertNotIn(str(self.root), "".join(lines))

    def test_launcher_and_relocation(self):
        self.b.generate_launcher_scripts()
        launcher = (self.root / "start.bat").read_text()
        for option in ("--server.address 127.0.0.1", "--server.headless false", "--server.showEmailPrompt false",
                       "--browser.serverAddress 127.0.0.1", "DisableDelayedExpansion", "%~dp0",
                       '"%PYTHON_HOME%\\python.exe"', "PLAYWRIGHT_BROWSERS_PATH", "ffprobe.exe",
                       "chromium_headless_shell-" + self.browser["revision"]):
            self.assertIn(option, launcher)
        self.assertNotIn("setx ", launcher.lower())
        moved = self.temp / "Moved ! folder"
        self.root.rename(moved)
        env = build.runtime_env(moved)
        self.assertEqual((moved / "start.bat").read_text(), launcher)
        for var in ("PLAYWRIGHT_BROWSERS_PATH", "IMAGEIO_FFMPEG_EXE", "PIXELLE_VIDEO_ROOT"):
            self.assertTrue(Path(env[var]).is_relative_to(moved))
        self.assertNotIn("PYTHONPATH", env)

    def test_archive_paths_fit_legacy_windows(self):
        exe = build.browser_exe(self.root, self.browser)
        fixture = exe.parent / "PrivacySandboxAttestationsPreloaded/privacy-sandbox-attestations.dat"
        entry = build.zip_member(fixture.relative_to(self.root))
        self.assertTrue(entry.startswith("Pixelle/tools/"))
        self.assertLess(100 + 1 + len(entry), 260)
        with self.assertRaisesRegex(ValueError, "too long"):
            build.zip_member(Path("tools") / ("a" * 170))

    def test_remove_tls_fixtures_keep_ca(self):
        ignore = build.dependency_ignore(self.root)
        for sub in ("future/backports", "tornado"):
            self.assertEqual(ignore(self.root / sub, ["test", "module.py"]), ["test"])
        self.assertFalse(ignore(self.root / "certifi", ["cacert.pem"]))

    def test_missing_files_and_contamination(self):
        app = self.root / build.APP
        self.b.generate_launcher_scripts()
        files = ["Windows-terms.txt", "python/python.exe", "python/LICENSE.txt", "tools/ffmpeg/bin/ffmpeg.exe",
                 "tools/ffmpeg/bin/ffprobe.exe", "Pixelle-Video/web/app.py",
                 "Pixelle-Video/pixelle_video/__init__.py"]
        exe = build.browser_exe(self.root, self.browser)
        for path in [*(self.root / f for f in files), exe, exe.with_name("LICENSE.headless_shell")]:
            with self.assertRaisesRegex(ValueError, "Missing required"):
                self.b.validate({})
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"mock")
        manifest = {f.relative_to(app).as_posix(): build.sha256(f) for f in app.rglob("*.py")}
        self.b.validate(manifest)
        pem = self.root / "python/fixture.pem"
        pem.write_text("-----BEGIN " + "PRIVATE KEY-----")
        with self.assertRaisesRegex(ValueError, "Private key"):
            self.b.validate(manifest)
        pem.write_text("certificate")
        (self.root / "python/embedded.pth").write_text(r"C:\Development\python")
        with self.assertRaisesRegex(ValueError, "External"):
            self.b.validate(manifest)
        (self.root / "python/embedded.pth").write_text(".")
        (app / "config.yaml").write_text("personal")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            self.b.validate(manifest)
