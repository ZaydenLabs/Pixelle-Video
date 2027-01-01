"""Offline compatibility fixtures. No agent is launched."""
from contextlib import nullcontext
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pixelle_video.services.llm_providers import cli_install as install, compatibility as compat
from pixelle_video.services.llm_providers.base import LLMRequest, UnsupportedCapability, Unavailable

VERSIONS = {"codex": b"codex-cli 0.180.0", "copilot": b"GitHub Copilot CLI 1.0.129.\nRun 'copilot update'",
            "antigravity": b"1.6.6"}
NEW = {"codex": b"codex-cli 0.181.0", "copilot": b"GitHub Copilot CLI 1.0.130.", "antigravity": b"1.7.0"}


def help_output(mode):
    return "\n".join(f"  --{flag}  {compat._CONTRACTS[mode].get(flag, '')}"
                     for flag in compat._REQUIRED[mode].split())


class CompatibilityTests(unittest.IsolatedAsyncioTestCase):
    async def probe(self, provider, version, transport=None, missing=None, unsafe=False, exe="codex.exe"):
        mode = transport or provider

        async def run(args, data, cwd, timeout):
            self.assertEqual(data, b"")
            if args[1:] == ["--version"]:
                return 0, version, b""
            if args[-1] == "--help":
                command = [transport or "exec"] if provider == "codex" else []
                self.assertEqual(args[1:-1], command)
                data = help_output(mode)
                if missing:
                    data = data.replace("--"+missing, "--"+missing+"-different")
                if provider == "antigravity":
                    return 0, b"", data.encode()
                return 0, data.encode(), b""
            self.assertEqual(args[-2:], ["features", "list"])
            self.assertIn("shell_tool", args)
            self.assertEqual(args[args.index("image_generation")-1], "--enable" if transport else "--disable")
            rows = {name: flag == "--enable" for flag, name in zip(args[1:-2:2], args[2:-2:2])}
            if unsafe:
                rows["shell_tool"] = True
            return 0, "\n".join(f"{k} stable {str(v).lower()}" for k, v in rows.items()).encode(), b""

        with patch.object(compat, "run_cli", side_effect=run):
            return await compat.check_cli(provider, exe, ".", transport)

    async def test_known_and_newer(self):
        with patch.object(compat, "verified", return_value=nullcontext()):
            for provider in VERSIONS:
                for mode in ([None, "exec", "app-server"] if provider == "codex" else [None]):
                    with self.subTest(provider=provider, mode=mode):
                        self.assertTrue((await self.probe(provider, VERSIONS[provider], mode)).tested)
                        self.assertFalse((await self.probe(provider, NEW[provider], mode)).tested)

    async def test_unsupported_version(self):
        for raw in (b"0.179.0", b"1.0.0", b"0.181.0-beta", b"invalid"):
            with self.assertRaises(UnsupportedCapability):
                await self.probe("codex", b"codex-cli " + raw)

    async def test_missing_flag_blocks_even_known_release(self):
        for provider, transport, flag in [
                ("codex", None, "output-schema"), ("codex", "exec", "sandbox"),
                ("codex", "app-server", "stdio"), ("copilot", None, "deny-tool"),
                ("antigravity", None, "settings"), ("antigravity", None, "json-schema")]:
            with self.subTest(flag=flag), self.assertRaisesRegex(UnsupportedCapability, flag):
                await self.probe(provider, VERSIONS[provider], transport, flag)

    def test_changed_contract(self):
        for mode, term in [("codex", "JSONL"), ("copilot", "Deny rules win"), ("antigravity", "stream-json")]:
            with self.assertRaises(UnsupportedCapability):
                compat.check_help(mode, help_output(mode).replace(term, "unknown"))

    async def test_feature_not_effective(self):
        for mode in (None, "app-server"):
            with self.assertRaisesRegex(UnsupportedCapability, "shell_tool"):
                await self.probe("codex", NEW["codex"], mode, unsafe=True)

    async def test_incompatible_cli_never_receives_prompt(self):
        from pixelle_video.config.schema import LLMConfig
        from pixelle_video.services import codex_image
        from pixelle_video.services.llm_providers import antigravity, codex, copilot

        request = LLMRequest("private text", "", 0, 20)
        for name, module, adapter in (("codex", codex, codex.CodexProvider),
                                      ("copilot", copilot, copilot.CopilotProvider),
                                      ("antigravity", antigravity, antigravity.AntigravityProvider)):
            with (self.subTest(name=name), patch.object(module, "executable", return_value="fake.exe"),
                  patch.object(module, "run_cli") as launch,
                  patch.object(compat, "run_cli", side_effect=[(0, NEW[name], b""), (0, b"", b"")]) as checks):
                with self.assertRaises(UnsupportedCapability):
                    await adapter(LLMConfig()).generate(request)
                self.assertEqual(checks.await_count, 2)
                self.assertTrue(all(call.args[1] == b"" for call in checks.await_args_list))
                launch.assert_not_called()
        for mode in ("exec", "app-server"):
            with (patch.object(codex_image, "executable", return_value="fake.exe"),
                  patch.object(codex_image, "run_cli") as launch,
                  patch.object(compat, "run_cli", side_effect=[(0, NEW["codex"], b""), (0, b"", b"")])):
                with self.assertRaises(UnsupportedCapability):
                    await codex_image.native_image("$imagegen private text", 60, transport=mode)
                launch.assert_not_called()

    @unittest.skipUnless(os.name == "nt", "Windows binaries")
    async def test_exec_requires_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(UnsupportedCapability, "codex-code-mode-host"):
                await self.probe("codex", NEW["codex"], "exec", exe=str(Path(tmp) / "codex.exe"))


@unittest.skipUnless(os.name == "nt", "Windows file validation")
class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, {"LOCALAPPDATA": str(self.root), "APPDATA": str(self.root),
                                                 "PATH": str(self.root)}))
        self.enterContext(patch.object(Path, "home", return_value=self.root))

    def binary(self, relative, payload=b"codex-cli"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return path

    def test_signed_npm_layouts_and_agy_custom_directory(self):
        examples = [
            ("codex", "npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-x64/"
             "vendor/x86_64-pc-windows-msvc/bin/codex.exe", b"codex-cli"),
            ("copilot", "npm/node_modules/@github/copilot-win32-x64/copilot.exe",
             "GitHub Copilot CLI".encode("utf-16le")),
            ("antigravity", "Programs/agy/bin/agy.exe", b"Antigravity CLI")]
        for provider, rel, label in examples:
            path = self.binary(rel, label)
            with patch.dict(os.environ, {"PATH": str(path.parent)}), patch.object(
                    install, "_publisher", return_value=install._PUBLISHERS[path.name]):
                self.assertEqual(install.discover(provider), str(path))

    def test_standalone_link_only_to_official_release(self):
        release = self.binary(".codex/packages/standalone/releases/0.181.0-x86_64-pc-windows-msvc/bin/codex.exe")
        for target, ok in [(release, True), (self.binary("other/codex.exe"), False)]:
            with patch.object(Path, "resolve", return_value=target):
                self.assertEqual(target in list(install._locations("codex", self.root, None, self.root)), ok)

    def test_path_and_wrappers_ignored(self):
        self.binary("agy.exe")
        self.binary("agy/bin/agy.cmd")
        with self.assertRaises(Unavailable):
            install.discover("antigravity")

    def test_unsigned_wrong_vendor_or_wrong_product(self):
        self.binary("agy/bin/agy.exe", b"another product")
        for publisher in (None, "GitHub, Inc.", "Google LLC"):
            with patch.object(install, "_publisher", return_value=publisher), self.assertRaises(Unavailable):
                install.discover("antigravity")

    def test_replaced_after_discovery(self):
        path = self.binary("agy/bin/agy.exe", b"Antigravity CLI")
        with patch.object(install, "_publisher", return_value="Google LLC"):
            exe = install.discover("antigravity")
            path.write_bytes(b"different executable")
            with self.assertRaises(Unavailable), install.verified(path, pinned=exe.identity):
                self.fail("changed file accepted")

    def test_hardlinked_helper_rejected(self):
        helper = self.root / "codex-code-mode-host.exe"
        helper.hardlink_to(self.binary("other.exe"))
        with self.assertRaises(Unavailable), install.verified(helper):
            self.fail("linked helper accepted")
