"""Offline checks for the portable setup. All HTTP is simulated."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

import build
from templates import first_run as setup


class FirstRunTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="setup test ")))
        self.part = self.root / "cache.part"
        self.opener = self.enterContext(patch.object(setup, "build_opener")).return_value
        self.spec = dict(download_url="https://storage.googleapis.com/example.zip",
                         bytes=6, sha256=hashlib.sha256(b"abcdef").hexdigest(),
                         expanded=50, label="Test", tree="invalid")

    def response(self, body, status=200, content_range=""):
        response = io.BytesIO(body)
        response.status = status
        response.headers = {"Content-Range": content_range}
        return response

    def test_interrupted_then_resume(self):
        self.opener.open.side_effect = [self.response(b"abc"), self.response(b"def", 206, "bytes 3-5/6")]
        with self.assertRaisesRegex(setup.SetupError, "interrupted"):
            setup.download(self.spec, self.part)
        setup.download(self.spec, self.part)
        self.assertEqual(self.opener.open.call_args.args[0].get_header("Range"), "bytes=3-")
        self.assertEqual(self.part.read_bytes(), b"abcdef")

    def test_bad_range_restarts(self):
        self.part.write_bytes(b"abc")
        self.opener.open.side_effect = [self.response(b"abc", 206, "bytes 0-2/6"), self.response(b"abcdef")]
        setup.download(self.spec, self.part)
        self.assertEqual(self.opener.open.call_count, 2)
        self.assertIsNone(self.opener.open.call_args.args[0].get_header("Range"))

    def test_server_ignores_range(self):
        self.part.write_bytes(b"abc")
        self.opener.open.return_value = self.response(b"abcdef")
        setup.download(self.spec, self.part)
        self.assertEqual(self.part.read_bytes(), b"abcdef")

    def test_range_not_satisfiable(self):
        self.part.write_bytes(b"abc")
        error = setup.HTTPError(self.spec["download_url"], 416, "Range", {}, io.BytesIO())
        self.opener.open.side_effect = [error, self.response(b"abcdef")]
        setup.download(self.spec, self.part)
        self.assertEqual(self.part.read_bytes(), b"abcdef")
        self.assertEqual(self.opener.open.call_count, 2)

    def test_wrong_tree_preserves_existing_installation(self):
        target = self.root / "tools/ffmpeg"
        target.mkdir(parents=True)
        (target / "existing").touch()
        with zipfile.ZipFile(self.part, "w") as archive:
            archive.writestr("runtime/bin/ffmpeg.exe", b"unexpected")
        spec = dict(self.spec, bytes=self.part.stat().st_size, sha256=setup.digest(self.part))
        self.opener.open.return_value = self.response(self.part.read_bytes())
        with patch("builtins.input", return_value="y"), self.assertRaisesRegex(setup.SetupError, "tested runtime"):
            setup.setup(self.root, {"ffmpeg": spec})
        self.assertTrue((target / "existing").exists())
        self.assertFalse((target / "bin").exists())

    def test_checksum_and_cache(self):
        self.opener.open.side_effect = [self.response(b"xxxxxx"), self.response(b"abcdef")]
        with self.assertRaisesRegex(setup.SetupError, "SHA256"):
            setup.download(self.spec, self.part)
        self.assertFalse(self.part.exists())
        self.part.write_bytes(b"xxxxxx")
        setup.download(self.spec, self.part)
        setup.download(self.spec, self.part)
        self.assertEqual(self.opener.open.call_count, 2)

    def test_reject_unsafe_archives(self):
        for member in ("../bad", r"..\bad", "/bad", "CON", "x:y", "a./bad"):
            with zipfile.ZipFile(self.part, "w") as z:
                z.writestr(member, b"x")
            with self.assertRaises(setup.SetupError):
                setup.extract(self.part, self.root / "new")
        self.part.write_bytes(b"invalid")
        with self.assertRaises(zipfile.BadZipFile):
            setup.extract(self.part, self.root / "new")

    def test_reject_untrusted_redirect(self):
        for url in ("https://github.com.evil.test/example", "http://github.com/example"):
            with self.assertRaises(setup.SetupError):
                setup.trusted(url)

    def test_lock(self):
        with setup.exclusive(self.root), self.assertRaises(setup.SetupError), setup.exclusive(self.root):
            self.fail()

    def test_rollback(self):
        target = self.root / "tools"
        target.mkdir()
        (target / "old").touch()
        with self.assertRaises(OSError):
            setup.publish(self.root / "missing", target)
        self.assertTrue((target / "old").exists())

    def test_cancel_and_disk_space(self):
        specs = {"ffmpeg": self.spec}
        with patch("builtins.input", return_value="n"), self.assertRaisesRegex(setup.SetupError, "cancelled"):
            setup.setup(self.root, specs)
        with patch.object(setup.shutil, "disk_usage", return_value=Mock(free=0)), \
                self.assertRaisesRegex(setup.SetupError, "disk space"):
            setup.setup(self.root, specs)
        self.opener.open.assert_not_called()

    def test_repair_only_missing_and_offline_restart(self):
        browser = self.root / "tools/playwright"
        browser.mkdir(parents=True)
        (browser / "file").write_bytes(b"browser")
        fixture = self.root / "fixture"
        (fixture / "bin").mkdir(parents=True)
        (fixture / "bin/ffmpeg.exe").write_bytes(b"test")
        with zipfile.ZipFile(self.part, "w") as z:
            z.write(fixture / "bin/ffmpeg.exe", "Gyan/bin/ffmpeg.exe")
        self.opener.open.return_value = self.response(self.part.read_bytes())
        specs = dict(playwright=dict(self.spec, tree=setup.fingerprint(browser)),
                     ffmpeg=dict(self.spec, bytes=self.part.stat().st_size,
                                 sha256=setup.digest(self.part), tree=setup.fingerprint(fixture)))
        target = self.root / "tools/ffmpeg"
        target.mkdir()
        (target / "corrupt").touch()
        with patch("builtins.input", return_value="y") as consent:
            setup.setup(self.root, specs)
            setup.setup(self.root, specs)
        consent.assert_called_once()
        self.opener.open.assert_called_once()
        self.assertTrue((target / "bin/ffmpeg.exe").exists())
        self.assertTrue((self.root / "tools/ffmpeg.previous/corrupt").exists())

    def test_single_binary_and_bgm(self):
        ignore = build.dependency_ignore(self.root)
        self.assertEqual(ignore(self.root / "imageio_ffmpeg/binaries", ["ffmpeg-x.exe", "__init__.py"]),
                         ["ffmpeg-x.exe"])
        self.assertFalse(build.allowed("bgm/default.mp3"))
        env = build.runtime_env(self.root)
        self.assertEqual(env["IMAGEIO_FFMPEG_EXE"], env["FFMPEG_BINARY"])
        with self.assertRaisesRegex(ValueError, "TOFU"):
            build.WindowsPackageBuilder(browser_sha256=build.LOCAL_ARCHIVE).preflight()
