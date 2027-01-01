"""Version-tested local Codex exec adapter. Text in, one final message out."""
import json
import os
import re
import tempfile
from pathlib import Path

from .base import (AuthenticationError, InvalidResponse, LLMRequest, ProbeResult,
                   ProviderError, ProviderResult, QuotaExceeded, Unavailable, UnsupportedCapability)
from .cli_runner import run_cli

VERSION = "codex-cli 0.180.0"
DISABLED = ("shell_tool", "view_image", "apps", "browser_use", "computer_use",
            "hooks", "plugins", "image_generation", "multi_agent_v2", "code_mode",
            "skill_mcp_dependency_install", "memories", "external_agent_memory_import")
FLAGS = [arg for feature in DISABLED for arg in ("--disable", feature)]
FLAGS += ["--enable", "skip_host_skill_discovery"]


def executable():
    local = os.environ.get("LOCALAPPDATA")
    if os.name != "nt" or not local:
        raise Unavailable("Codex requires Windows and a local user profile")
    path = Path(local) / "Programs/OpenAI/Codex/bin/codex.exe"
    release = Path.home() / ".codex/packages/standalone/releases/0.180.0-x86_64-pc-windows-msvc/bin/codex.exe"
    path = path.resolve()
    if path not in {release, Path(local) / "Programs/OpenAI/Codex/bin/codex.exe"} or not path.is_file() or path.drive.startswith("\\\\"):
        raise Unavailable("Codex CLI not found in the supported OpenAI installation")
    return str(path)


def _fail(diagnostics):
    message = diagnostics.lower()
    if any(s in message for s in ("quota", "usage limit", "rate limit", "429", "credits")):
        raise QuotaExceeded("Codex usage limit reached")
    if any(s in message for s in ("unauthorized", "authentication", "401", "login", "log in", "sign in")):
        raise AuthenticationError("Codex requires ChatGPT login")
    for reason in ("unexpected argument", "unknown feature", "invalid schema", "invalid config",
                   "model is not supported", "failed to connect", "permission denied",
                   "access is denied", "sandbox", "stream disconnected", "invalid_request_error"):
        if reason in message:
            raise ProviderError(f"Codex execution failed ({reason})")
    raise ProviderError("Codex execution failed")


def parse_result(code, out, err, final=None):
    if code:
        _fail((err + out).decode("utf-8", "replace"))
    messages = []
    usage = None
    try:
        for line in out.decode("utf-8").splitlines():
            event = json.loads(line)
            kind = event["type"]
            if kind in {"error", "turn.failed"}:
                _fail(line)
            if usage is not None:
                raise InvalidResponse("Unexpected event after completion")
            if kind == "turn.completed":
                usage = event.get("usage") or {}
            elif kind in {"item.started", "item.updated", "item.completed"}:
                item = event["item"]
                tag = item["type"]
                # exec_events.rs distinguishes nonfatal ErrorItem and plan metadata
                # from top-level errors, commands, MCP and file changes.
                if tag in ("reasoning", "todo_list", "error"):
                    continue
                if tag != "agent_message":
                    known = {"command_execution", "file_change", "mcp_tool_call", "tool_call",
                             "function_call_output", "hook_prompt", "sub_agent_activity",
                             "collab_tool_call", "web_search"}
                    label = tag if tag in known else "unknown"
                    raise UnsupportedCapability(f"Disallowed Codex item ({label})")
                if kind == "item.completed" and item.get("phase") != "commentary":
                    messages.append(item["text"])
            elif kind not in {"thread.started", "turn.started"}:
                raise InvalidResponse("Unknown Codex event")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise InvalidResponse("Invalid Codex event stream") from None
    if (not isinstance(usage, dict) or len(messages) != 1 or
            not isinstance(messages[0], str) or not messages[0].strip()):
        raise InvalidResponse("Expected one completed Codex response")
    if final is not None and final.strip() != messages[0].strip():
        raise InvalidResponse("Codex final message mismatch")
    tokens = {k: usage[k] for k in ("input_tokens", "cached_input_tokens", "output_tokens",
                                    "reasoning_output_tokens") if type(usage.get(k)) is int}
    return ProviderResult(messages[0].strip(), tokens)


def _strict_schema(value):
    if isinstance(value, list):
        return [_strict_schema(x) for x in value]
    if not isinstance(value, dict):
        return value
    result = {k: _strict_schema(v) for k, v in value.items()}
    if result.get("type") == "object":
        result["additionalProperties"] = False
        result["required"] = list(result.get("properties", {}))
    return result


class CodexProvider:
    capabilities = frozenset({"text", "json", "json_schema", "usage", "timeout", "cancel"})

    def __init__(self, config):
        self.config = config

    async def _check(self, exe, cwd):
        code, out, _ = await run_cli([exe, "--version"], b"", cwd, 10)
        if code or out.decode("utf-8", "replace").strip() != VERSION:
            raise Unavailable("Unsupported Codex version. Expected " + VERSION)
        code, out, _ = await run_cli([exe, *FLAGS, "features", "list"], b"", cwd, 10)
        features = {p[0]: p[-1] for row in out.splitlines() if len(p := row.split()) >= 3}
        if (code or any(features.get(k.encode()) != b"false" for k in DISABLED)
                or features.get(b"skip_host_skill_discovery") != b"true"):
            raise Unavailable("Cannot verify Codex tool restrictions")
        code, out, err = await run_cli([exe, "login", "status"], b"", cwd, 10)
        if code or b"Logged in using ChatGPT" not in (out + err):
            raise AuthenticationError("Use codex login with a ChatGPT account")

    async def probe(self):
        try:
            with tempfile.TemporaryDirectory(prefix="pixelle-probe-") as cwd:
                await self._check(executable(), cwd)
            return ProbeResult(True, VERSION + " / ChatGPT")
        except ProviderError as exc:
            return ProbeResult(False, str(exc))

    async def generate(self, request: LLMRequest):
        if request.options or (request.model and not re.fullmatch(r"[a-zA-Z0-9][\w.-]{0,99}", request.model)):
            raise UnsupportedCapability("Unsupported Codex model or arguments")
        exe = executable()
        with tempfile.TemporaryDirectory(prefix="pixelle-inference-") as cwd:
            root = Path(cwd).resolve()
            if any((p / ".git").exists() or (p / "AGENTS.md").exists() for p in root.parents):
                raise Unavailable("CLI working directory inherits project context")
            await self._check(exe, cwd)
            args = [exe, "exec", "--json", "--color", "never", "--ephemeral",
                    "--ignore-user-config", "--skip-git-repo-check", "--no-read-memories",
                    "--no-subagents", "--web-search", "disabled", "--sandbox", "read-only",
                    *FLAGS]
            if request.model:
                args.extend(["--model", request.model])
            if request.schema:
                path = root / "response.json"
                path.write_text(json.dumps(_strict_schema(request.schema)), encoding="utf-8")
                args.extend(["--output-schema", str(path)])
            prompt = ("Respond directly to the following writing task without tools. "
                      "Return only the requested content.\n" + request.prompt)
            last = root / "answer.txt"
            args.extend(["--output-last-message", str(last), "-"])
            result = await run_cli(args, prompt.encode("utf-8"), cwd, self.config.timeout_s)
            final = None
            if last.exists():
                if last.resolve() != last or last.stat().st_size > 1048576:
                    raise InvalidResponse("Invalid Codex output file")
                try:
                    final = last.read_text(encoding="utf-8")
                except UnicodeError:
                    raise InvalidResponse("Invalid Codex output encoding") from None
            return parse_result(*result, final=final)
