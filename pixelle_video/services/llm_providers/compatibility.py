"""Fail-closed, prompt-free checks shared by settings and actual CLI calls."""
from dataclasses import dataclass
from pathlib import Path
import re
import tempfile

from .base import Unavailable, UnsupportedCapability
from .cli_install import discover, verified
from .cli_runner import run_cli

TESTED = {"codex": "0.180.0", "copilot": "1.0.129", "antigravity": "1.6.6"}
_PREFIX = {"codex": "codex-cli ", "copilot": "GitHub Copilot CLI ", "antigravity": ""}
_EXEC = ("config web-search enable disable no-read-memories no-subagents sandbox "
         "skip-git-repo-check ephemeral ignore-user-config color json")
_REQUIRED = {
    "codex": _EXEC + " output-schema output-last-message model",
    "exec": _EXEC,
    "app-server": "config enable disable stdio forced-login-method",
    "copilot": ("no-auto-update no-custom-instructions disable-builtin-mcps disable-client-telemetry "
                "no-eager-powershell-resolution no-ask-user no-color silent stream output-format "
                "sync-session log-dir usage-output-file model available-tools deny-tool"),
    "antigravity": ("no-server disable-slash-commands settings input-format output-format "
                    "print-timeout log-file model json-schema"),
}
_CONTRACTS = {
    "codex": {"json": "JSONL", "sandbox": "read-only", "web-search": "disabled"},
    "exec": {"json": "JSONL", "sandbox": "workspace-write", "web-search": "disabled"},
    "app-server": {"forced-login-method": "chatgpt", "stdio": "stdio"},
    "antigravity": {"input-format": "stream-json", "output-format": "stream-json"},
    "copilot": {"output-format": "text", "stream": "off",
                "available-tools": "Only these tools will be available",
                "deny-tool": "Deny rules win over every allow"},
}


@dataclass(frozen=True)
class Compatibility:
    version: str
    tested: bool


def parse_version(provider, output):
    line = output.decode("utf-8", "replace").strip().partition("\n")[0].strip()
    suffix = r"\.?" if provider == "copilot" else ""
    match = re.fullmatch(re.escape(_PREFIX[provider]) + r"([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})" + suffix, line)
    if not match:
        raise UnsupportedCapability(f"Unrecognized {provider} version. Use stable {TESTED[provider]}.")
    version = match[1]
    actual = tuple(map(int, version.split(".")))
    baseline = tuple(map(int, TESTED[provider].split(".")))
    if actual < baseline or actual[0] != baseline[0]:
        raise UnsupportedCapability(f"{provider} {version} outside supported range. Use {TESTED[provider]}.")
    return Compatibility(version, version == TESTED[provider])


def check_help(mode, output):
    # Ignore examples and mentions of options outside their own help entry.
    sections = re.split(r"(?m)^[ \t]*(?:-\w, +)?--([\w-]+)(?=[ \t\r\n=\[]|$)", output)
    options = dict(zip(sections[1::2], sections[2::2]))
    for flag in _REQUIRED[mode].split():
        expected = _CONTRACTS[mode].get(flag, "")
        if flag not in options or expected not in " ".join(options[flag].split()):
            raise UnsupportedCapability(f"Cannot verify {mode} --{flag}")


async def _features(exe, cwd, transport):
    from .codex import DISABLED, FLAGS
    flags = FLAGS
    disabled = DISABLED
    if transport:
        from ..codex_image import FLAGS as image_flags, TOOLS_OFF
        flags, disabled = image_flags, TOOLS_OFF
        if transport == "exec":
            flags = [*flags, "--disable", "defer_image_generation"]
            disabled = (*disabled, "defer_image_generation")
    code, out, _ = await run_cli([exe, *flags, "features", "list"], b"", cwd, 15)
    expected = {name: "false" for name in disabled}
    expected["skip_host_skill_discovery"] = "true"
    if transport:
        expected["image_generation"] = "true"
    rows = [line.split() for line in out.decode("utf-8", "replace").splitlines()]
    for name, value in expected.items():
        if code or [row[-1] for row in rows if len(row) >= 3 and row[0] == name] != [value]:
            raise UnsupportedCapability(f"Cannot verify Codex feature {name}={value}")


async def check_cli(provider, exe, cwd, transport=None):
    if transport is not None and (provider != "codex" or transport not in ("exec", "app-server")):
        raise UnsupportedCapability("Unknown CLI transport")
    code, out, _ = await run_cli([exe, "--version"], b"", cwd, 15)
    status = parse_version(provider, out if not code else b"")
    try:
        command = [transport or "exec"] if provider == "codex" else []
        code, out, err = await run_cli([exe, *command, "--help"], b"", cwd, 15)
        check_help(transport or provider, "" if code else (out or err).decode("utf-8", "replace"))
        if provider == "codex":
            if transport == "exec":
                with verified(Path(exe).with_name("codex-code-mode-host.exe")):
                    pass
            await _features(exe, cwd, transport)
    except (Unavailable, UnsupportedCapability) as exc:
        raise UnsupportedCapability(
            f"{provider} {status.version} incompatible. {exc}. Repair the installation or use {TESTED[provider]}."
        ) from None
    return status


async def inspect_cli(provider, transport=None):
    exe = discover(provider)
    with tempfile.TemporaryDirectory(prefix="pixelle-check-") as tmp:
        if any((p / f).exists() for p in Path(tmp).resolve().parents
               for f in (".git", "AGENTS.md", "GEMINI.md", ".agents/hooks.json", ".agents/mcp_config.json")):
            raise Unavailable("CLI check directory inherits project context")
        return await check_cli(provider, exe, tmp, transport)
