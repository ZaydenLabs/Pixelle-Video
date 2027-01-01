"""GitHub Copilot CLI text provider."""
import json
import os
import re
import tempfile
from pathlib import Path

from .base import (
    AuthenticationError,
    InvalidResponse,
    LLMRequest,
    ProbeResult,
    ProviderError,
    ProviderResult,
    ProviderTimeout,
    QuotaExceeded,
    Unavailable,
    UnsupportedCapability,
)
from .cli_runner import run_cli

_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}\Z")
_MAX_USAGE_BYTES = 1_048_576


def executable() -> str:
    if os.name != "nt":
        raise Unavailable("Copilot CLI isolation is currently supported on Windows only")
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise Unavailable("Copilot CLI requires a local Windows user profile")
    directory = (Path(local) / "GitHubCopilotCLI").resolve()
    path = directory / "copilot.exe"
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        raise Unavailable("GitHub Copilot CLI was not found in its supported installation") from None
    if resolved.parent != directory or resolved.name.lower() != "copilot.exe" or resolved.drive.startswith("\\\\"):
        raise Unavailable("GitHub Copilot CLI installation path is not trusted")
    return str(resolved)


def _usage(path: Path) -> dict[str, int]:
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_USAGE_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    nano_aiu = data.get("totalNanoAiu")
    if type(nano_aiu) is int and nano_aiu >= 0:
        return {"total_nano_aiu": nano_aiu}
    return {}


def _raise_cli_error(code: int, out: bytes, err: bytes) -> None:
    diagnostic = (err + b"\n" + out).decode("utf-8", "replace").lower()
    # Windows ERROR_NOT_ENOUGH_QUOTA refers to local resources, not AI credits.
    if any(term in diagnostic for term in (
        "winerror 1816", "os error 1816", "error_not_enough_quota",
        "not enough quota is available to process this command",
    )):
        raise Unavailable("Windows could not allocate resources for GitHub Copilot CLI (1816)")
    if any(term in diagnostic for term in (
        "not authenticated", "not logged in", "login required", "authentication required",
        "failed to authenticate", "copilot access is not enabled", "unauthorized",
    )):
        raise AuthenticationError("GitHub Copilot CLI authentication is required")
    if any(term in diagnostic for term in (
        "quota", "rate limit", "usage limit", "premium request limit", "credit limit",
        "insufficient premium requests",
    )):
        raise QuotaExceeded("GitHub Copilot usage limit reached")
    if any(term in diagnostic for term in ("unknown argument", "unexpected argument", "invalid option")):
        raise UnsupportedCapability("Installed GitHub Copilot CLI does not support a required option")
    raise ProviderError(f"GitHub Copilot CLI failed (exit code {code})")


class CopilotProvider:
    capabilities = frozenset({"text", "json", "json_schema", "model", "timeout", "cancel", "usage"})

    def __init__(self, config):
        self.config = config

    async def probe(self) -> ProbeResult:
        try:
            result = await self.generate(LLMRequest(
                prompt="Reply with exactly: COPILOT_OK",
                model=self.config.copilot_model,
                temperature=0.0,
                max_tokens=20,
                operation="connection_test",
            ))
            if result.text != "COPILOT_OK":
                raise InvalidResponse("GitHub Copilot connection test returned an unexpected response")
            return ProbeResult(True, "GitHub Copilot CLI is authenticated and responding")
        except ProviderError as exc:
            return ProbeResult(False, str(exc))

    async def generate(self, request: LLMRequest) -> ProviderResult:
        if request.options:
            raise UnsupportedCapability("GitHub Copilot CLI does not support API-specific options")
        model = request.model or self.config.copilot_model
        if model and not _MODEL.fullmatch(model):
            raise UnsupportedCapability("Invalid GitHub Copilot model name")

        prompt = request.prompt
        if request.schema:
            prompt = (
                "Return only one valid JSON value matching this JSON Schema. "
                "Do not add Markdown, prose, or fields not allowed by the schema.\n"
                "JSON Schema:\n"
                + json.dumps(request.schema, ensure_ascii=False, separators=(",", ":"))
                + "\n\nRequest:\n"
                + prompt
            )
        payload = prompt.encode("utf-8")
        exe = executable()
        with tempfile.TemporaryDirectory(prefix="pixelle-copilot-") as temp:
            root = Path(temp).resolve()
            if any((parent / ".git").exists() or (parent / "AGENTS.md").exists() for parent in root.parents):
                raise Unavailable("Copilot working directory inherits project context")
            usage_path = root / "usage.json"
            log_path = root / "logs"
            log_path.mkdir()
            argv = [
                exe,
                "--no-auto-update",
                "--no-custom-instructions",
                "--disable-builtin-mcps",
                "--disable-client-telemetry",
                "--no-eager-powershell-resolution",
                "--no-ask-user",
                "--no-color",
                "--silent",
                "--stream", "off",
                "--output-format", "text",
                "--sync-session=off",
                "--log-dir", str(log_path),
                "--usage-output-file", str(usage_path),
            ]
            if model:
                argv.extend(["--model", model])
            # Empty --available-tools falls back to the CLI defaults; use a nonmatching
            # sentinel and deny each permission class so no discovered tool can run.
            argv.extend([
                "--available-tools=__none__",
                "--deny-tool=read",
                "--deny-tool=write",
                "--deny-tool=shell",
                "--deny-tool=url",
                "--deny-tool=memory",
                "--deny-tool=MCP-SERVER",
            ])
            try:
                code, out, err = await run_cli(argv, payload, str(root), self.config.copilot_timeout_s)
            except ProviderTimeout:
                raise ProviderTimeout("GitHub Copilot CLI timed out") from None
            except Unavailable:
                raise Unavailable("Cannot start GitHub Copilot CLI in the isolated process environment") from None

            if code:
                _raise_cli_error(code, out, err)
            try:
                text = out.decode("utf-8").strip()
            except UnicodeError:
                raise InvalidResponse("GitHub Copilot returned invalid UTF-8") from None
            if not text:
                raise InvalidResponse("GitHub Copilot returned an empty response")
            return ProviderResult(text, _usage(usage_path))
