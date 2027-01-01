"""Bounded binary pipes and a per-user Windows process slot across event loops."""
import asyncio
import os
import subprocess
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path

from .base import InvalidResponse, Unavailable, ProviderTimeout, UnsupportedCapability
from .cli_install import Executable, verified


def _run(argv, data, cwd, deadline, cancelled, protocol=None, diagnostics=None, image_exec=False):
    import msvcrt
    from .windows_job import WindowsJob

    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
        "HOMEDRIVE", "HOMEPATH", "CODEX_HOME", "TEMP", "TMP", "SYSTEMDRIVE",
    }}
    env["PATH"] = str(Path(os.environ["SYSTEMROOT"]) / "System32")
    env["NO_COLOR"] = "1"

    def check():
        if cancelled.is_set() or time.monotonic() >= deadline:
            raise ProviderTimeout("CLI deadline exceeded")

    with (Path(tempfile.gettempdir()) / "pixelle-codex.lock").open("a+b") as lock:
        while True:
            check()
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except PermissionError:
                cancelled.wait(0.05)
        host = None
        if image_exec:
            from .codex import executable
            if argv[:2] != [executable(), "exec"] or diagnostics is None:
                raise UnsupportedCapability("Invalid image executable")
            host = Path(argv[0]).with_name("codex-code-mode-host.exe")
            if not host.is_file() or host.resolve() != host:
                raise Unavailable("Packaged Codex image host unavailable")
        with ExitStack() as locks, WindowsJob(image_host=host) as job:
            if isinstance(argv[0], Executable):
                path = Path(argv[0])
                locks.enter_context(verified(path, pinned=argv[0].identity))
            if host:
                locks.enter_context(verified(host))
            check()
            proc = subprocess.Popen(
                argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                # DETACHED_PROCESS avoids a hidden conhost consuming the only
                # helper slot. DEBUG_PROCESS gates child startup for image exec.
                stderr=subprocess.PIPE, creationflags=4 | (0x8 | 1 if host else subprocess.CREATE_NO_WINDOW),
                bufsize=0, close_fds=True,
            )
            out, err = bytearray(), bytearray()
            overflow = threading.Event()

            def drain(pipe, dest, limit):
                while chunk := pipe.read(16384):
                    if len(dest) + len(chunk) > limit:
                        overflow.set()
                        return
                    dest.extend(chunk)

            def send():
                try:
                    with proc.stdin:
                        remaining = memoryview(data)
                        while remaining:
                            remaining = remaining[proc.stdin.write(remaining):]
                except BrokenPipeError:
                    pass

            threads = []
            replies = []
            finished = threading.Event()

            def exchange():
                try:
                    replies.append(protocol(proc.stdin, proc.stdout))
                except Exception as exc:
                    replies.append(exc)
                finally:
                    finished.set()
            try:
                job.start(proc)
                workers = [(drain, (proc.stderr, err, 65536))]
                if protocol is None:
                    workers.extend([(drain, (proc.stdout, out, 1048576)), (send, ())])
                else:
                    workers.append((exchange, ()))
                for target, args in workers:
                    thread = threading.Thread(target=target, args=args, daemon=True)
                    thread.start()
                    threads.append(thread)
                while proc.poll() is None and not finished.is_set():
                    check()
                    if overflow.is_set():
                        raise InvalidResponse("CLI output exceeded limit")
                    if host:
                        job.pump(proc, diagnostics)
                    else:
                        cancelled.wait(0.025)
            finally:
                terminated = proc.poll() is None
                if host:
                    job.stop_tree(proc, diagnostics)
                elif terminated:
                    proc.kill()
                proc.wait(timeout=5)
                for thread in threads:
                    thread.join(timeout=2)
                for pipe in (proc.stdin, proc.stdout, proc.stderr):
                    pipe.close()
                if diagnostics is not None:
                    diagnostics.update(exit_code=proc.returncode, stopped_by_host=terminated,
                                       protocol_finished=finished.is_set(), stderr_bytes=len(err))
            if overflow.is_set():
                raise InvalidResponse("CLI output exceeded limit")
            if protocol is not None:
                if not replies:
                    raise InvalidResponse("Incomplete CLI protocol")
                if isinstance(replies[0], Exception):
                    raise replies[0]
                return replies[0]
            return proc.returncode, bytes(out), bytes(err)


async def run_cli(argv, data, cwd, timeout_s, *, protocol=None, diagnostics=None, image_exec=False):
    if os.name != "nt":
        raise UnsupportedCapability("Codex isolation requires Windows")
    if len(data) > 262144 or b"\0" in data:
        raise UnsupportedCapability("Invalid CLI input size or encoding")
    stop = threading.Event()
    deadline = time.monotonic() + timeout_s
    args = (argv, data, cwd, deadline, stop)
    if image_exec:
        args += (protocol, diagnostics, True)
    elif protocol is not None or diagnostics is not None:
        args += (protocol, diagnostics)
    task = asyncio.create_task(asyncio.to_thread(_run, *args))
    try:
        await asyncio.wait({task})
        return task.result()
    except asyncio.CancelledError:
        stop.set()
        try:
            await task
        except (ProviderTimeout, OSError, subprocess.SubprocessError):
            pass
        raise
    except (OSError, subprocess.SubprocessError):
        raise Unavailable("Cannot start or isolate CLI process") from None
