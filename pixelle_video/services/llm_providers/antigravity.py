"""One local Antigravity print turn, with a permission check before stdin."""
import io
import json
import os
import re
import tempfile
from pathlib import Path

from .base import (AuthenticationError, InvalidResponse, LLMRequest, ProbeResult,
                   ProviderError, ProviderResult, ProviderTimeout, QuotaExceeded,
                   Unavailable, UnsupportedCapability)
from .cli_runner import run_cli

_DENY = ["command(*)", "unsandboxed(*)", "read_file(*)", "write_file(*)",
         "read_url(*)", "execute_url(*)", "mcp(*)"]
_SETTINGS = {"agentMode": "", "toolPermission": "strict",
             "permissions": {"allow": [], "ask": [], "deny": _DENY}}
_TOKENS = {"input_tokens", "output_tokens", "cache_read_tokens", "thinking_tokens", "total_tokens"}


def executable():
    local = os.environ.get("LOCALAPPDATA")
    if os.name != "nt" or not local:
        raise Unavailable("Antigravity CLI requires a local Windows profile")
    path = Path(local) / "agy/bin/agy.exe"
    if (not path.is_absolute() or path.drive.startswith("\\\\")
            or not path.is_file() or path.resolve() != path):
        raise Unavailable("Antigravity CLI not found in the supported installation")
    return str(path)


async def _check(exe, cwd):
    code, out, _ = await run_cli([exe, "--version"], b"", cwd, 10)
    if code or out.strip() != b"1.6.6":
        raise UnsupportedCapability("Antigravity CLI 1.6.6 required for verified permissions")
    code, _, _ = await run_cli([exe, "login", "--status"], b"", cwd, 15)
    if code == 1:
        raise AuthenticationError("Sign in with agy login")
    if code:
        raise Unavailable("Cannot check Antigravity login")


async def check_login():
    """No inference. Discard CLI account details."""
    with tempfile.TemporaryDirectory(prefix="pixelle-agy-") as tmp:
        await _check(executable(), tmp)


def _error(result):
    detail = str(result.get("error", "")).lower()
    if any(x in detail for x in ("authentication required", "unauthenticated", "not logged in", "401")):
        raise AuthenticationError("Sign in with agy login")
    if any(x in detail for x in ("quota exceeded", "quota exhausted", "rate limit",
                                  "resource_exhausted", "429", "usage limit")):
        raise QuotaExceeded("Antigravity usage limit reached")
    if result.get("status") in ("TIMEOUT", "TIMED_OUT") or "timed out" in detail:
        raise ProviderTimeout("Antigravity timed out")
    if "model" in detail or "schema" in detail:
        raise UnsupportedCapability("Antigravity rejected the model or schema")
    raise ProviderError("Antigravity did not complete the text turn")


def _result(result, schema):
    if result.get("status") != "SUCCESS" or result.get("error"):
        _error(result)
    # agy can count internal structured-output steps in num_turns. Enforce
    # one user message and one terminal result at the stream boundary.
    text = result.get("response")
    if schema is not None:
        parsed = result.get("structured_output")
        if not isinstance(parsed, dict):
            raise InvalidResponse("Missing Antigravity structured output")
        text = json.dumps(parsed, ensure_ascii=False, allow_nan=False)
    if not isinstance(text, str) or not text.strip():
        raise InvalidResponse("Empty Antigravity response")
    usage = {k: v for k, v in (result.get("usage") or {}).items()
             if k in _TOKENS and type(v) is int and v >= 0}
    return ProviderResult(text.strip(), usage)


def _exchange(writer, reader, cwd, request, payload, model):
    stream = io.BufferedReader(reader)
    budget = 4 * 1024 * 1024

    def receive():
        nonlocal budget
        line = stream.readline(min(budget, 1024 * 1024))
        budget -= len(line)
        if not line.endswith(b"\n"):
            raise InvalidResponse("Incomplete Antigravity event stream")
        return json.loads(line)

    first = receive()
    if first.get("event") == "result":
        _error(first["result"])
    init = first.get("init", {})
    if (first.get("event") != "init" or init.get("permission_mode") != "strict"
            or (model and init.get("model") != model)
            or Path(init.get("cwd", "")) != cwd or init.get("json_schema") != request.schema):
        raise UnsupportedCapability("Cannot verify Antigravity isolation, model or schema")
    with writer:
        remaining = memoryview(payload)
        while remaining:
            n = writer.write(remaining)
            if not n:
                raise InvalidResponse("Incomplete Antigravity input")
            remaining = remaining[n:]
    while True:
        event = receive()
        if event.get("event") == "result":
            result = _result(event["result"], request.schema)
            if stream.read(1):
                raise InvalidResponse("Unexpected data after Antigravity result")
            return result
        if event.get("event") != "step_update":
            raise InvalidResponse("Unexpected Antigravity event")
        step = event["step_update"]
        if (step.get("step_type") in ("tool", "subagent") or step.get("tool_name")
                or step.get("tool_info") or step.get("subagent_info")):
            raise UnsupportedCapability("Antigravity attempted a non-text operation")


class AntigravityProvider:
    capabilities = frozenset({"text", "json", "json_schema", "model", "timeout", "cancel", "usage"})

    def __init__(self, config):
        self.config = config

    async def probe(self):
        try:
            result = await self.generate(LLMRequest("Reply with exactly: ANTIGRAVITY_OK",
                                                    self.config.antigravity_model, 0, 20))
            if result.text != "ANTIGRAVITY_OK":
                raise InvalidResponse("Unexpected Antigravity response")
            return ProbeResult(True, "Antigravity CLI OK")
        except ProviderError as exc:
            return ProbeResult(False, str(exc))

    async def generate(self, request):
        model = request.model or self.config.antigravity_model
        if request.options or (model and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", model)):
            raise UnsupportedCapability("Invalid Antigravity model or options")
        payload = (json.dumps({"event": "user", "message": {"content": request.prompt}},
                              ensure_ascii=False) + "\n").encode("utf-8")
        if len(payload) > 262144:
            raise UnsupportedCapability("Antigravity prompt too large")
        exe = executable()
        with tempfile.TemporaryDirectory(prefix="pixelle-agy-") as tmp:
            root = Path(tmp).resolve()
            markers = (".git", ".agents/hooks.json", ".agents/mcp_config.json", "AGENTS.md", "GEMINI.md")
            if any((p / f).exists() for p in root.parents for f in markers):
                raise Unavailable("Antigravity directory inherits project context")
            await _check(exe, tmp)
            timeout = self.config.antigravity_timeout_s
            argv = [exe, "--no-server", "--disable-slash-commands", "--settings", json.dumps(_SETTINGS),
                    "--input-format", "stream-json", "--output-format", "stream-json",
                    "--print-timeout", f"{timeout}s", "--log-file", str(root / "agy.log")]
            if model:
                argv.extend(["--model", model])
            if request.schema is not None:
                schema = root / "schema.json"
                schema.write_text(json.dumps(request.schema, ensure_ascii=False), encoding="utf-8")
                argv.extend(["--json-schema", str(schema)])

            def protocol(writer, reader):
                try:
                    return _exchange(writer, reader, root, request, payload, model)
                except (ValueError, KeyError, AttributeError, TypeError, OSError):
                    raise InvalidResponse("Malformed Antigravity stream") from None

            diagnostics = {}
            result = await run_cli(argv, b"", tmp, timeout, protocol=protocol, diagnostics=diagnostics)
            if diagnostics.get("exit_code"):
                raise ProviderError("Antigravity terminated unexpectedly")
            return result
