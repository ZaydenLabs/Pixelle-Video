"""Contain the CLI before its first instruction. No breakaway or arbitrary children."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import time
import re
from .base import UnsupportedCapability

kernel = c.WinDLL("kernel32", use_last_error=True)


def _api(name, result, *args):
    func = getattr(kernel, name)
    func.argtypes = args
    func.restype = result
    return func


class _Limits(c.Structure):
    # JOBOBJECT_BASIC_LIMIT_INFORMATION (the first two times are LARGE_INTEGER).
    _fields_ = [("process_time", c.c_longlong), ("job_time", c.c_longlong),
                ("flags", w.DWORD), ("min_ws", c.c_size_t), ("max_ws", c.c_size_t),
                ("active", w.DWORD), ("affinity", c.c_size_t),
                ("priority", w.DWORD), ("scheduling", w.DWORD)]


class _Extended(c.Structure):
    _fields_ = [("basic", _Limits), ("io", c.c_ulonglong * 6), ("memory", c.c_size_t * 4)]


class _Thread(c.Structure):
    _fields_ = [(name, w.DWORD) for name in ("size", "usage", "tid", "pid", "priority", "delta", "flags")]


_create = _api("CreateJobObjectW", w.HANDLE, w.LPVOID, w.LPCWSTR)
_limit = _api("SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)
_assign = _api("AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)
_close = _api("CloseHandle", w.BOOL, w.HANDLE)
_snapshot = _api("CreateToolhelp32Snapshot", w.HANDLE, w.DWORD, w.DWORD)
_first = _api("Thread32First", w.BOOL, w.HANDLE, w.LPVOID)
_next = _api("Thread32Next", w.BOOL, w.HANDLE, w.LPVOID)
_open = _api("OpenThread", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
_resume = _api("ResumeThread", w.DWORD, w.HANDLE)


def _resume_primary(pid):
    snapshot = _snapshot(4, 0)  # TH32CS_SNAPTHREAD
    if snapshot == w.HANDLE(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        entry = _Thread(c.sizeof(_Thread))
        found = _first(snapshot, c.byref(entry))
        while found:
            if entry.pid == pid:
                thread = _open(2, False, entry.tid)  # THREAD_SUSPEND_RESUME
                if not thread:
                    raise c.WinError(c.get_last_error())
                try:
                    if _resume(thread) != 1:
                        raise OSError("Cannot resume isolated process")
                    return
                finally:
                    _close(thread)
            entry.size = c.sizeof(entry)
            found = _next(snapshot, c.byref(entry))
        raise OSError("No primary thread")
    finally:
        _close(snapshot)


class _Event(c.Structure):
    # DEBUG_EVENT header followed by its pointer-aligned union. CREATE_PROCESS
    # and LOAD_DLL both put hFile first. EXCEPTION starts with a DWORD.
    _fields_ = [("kind", w.DWORD), ("pid", w.DWORD), ("tid", w.DWORD),
                ("data", c.c_size_t * 64)]


_wait = _api("WaitForDebugEvent", w.BOOL, w.LPVOID, w.DWORD)
_continue = _api("ContinueDebugEvent", w.BOOL, w.DWORD, w.DWORD, w.DWORD)
_filename = _api("GetFinalPathNameByHandleW", w.DWORD, w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD)
_terminate = _api("TerminateJobObject", w.BOOL, w.HANDLE, w.UINT)


def _system_console(path, process):
    """Only the Windows console bootstrap, never conhost with a custom command."""
    directory = c.create_unicode_buffer(1024)
    if not kernel.GetSystemDirectoryW(directory, len(directory)) or path != Path(directory.value) / "conhost.exe":
        return False
    info = c.create_string_buffer(4096)
    query = c.WinDLL("ntdll").NtQueryInformationProcess
    if query(w.HANDLE(process), 60, info, len(info), None) != 0:  # ProcessCommandLineInformation
        return False
    size = w.USHORT.from_buffer(info).value
    ptr = c.c_void_p.from_buffer(info, c.sizeof(c.c_void_p)).value
    if not ptr or ptr < c.addressof(info) or ptr + size > c.addressof(info) + len(info):
        return False
    cmd = c.wstring_at(ptr, size // 2)
    return bool(re.fullmatch(r'[^"]*conhost\.exe\s+0x[0-9a-f]+(?:\s+-ForceV1)?\s*', cmd, re.I))


class WindowsJob:
    def __init__(self, *, image_host=None):
        self.image_host = image_host
        self.active = set()

    def pump(self, proc, diagnostics):
        """Authorize only the packaged code-mode host before its first instruction."""
        event = _Event()
        if not _wait(c.byref(event), 25):
            if c.get_last_error() == 121:  # ERROR_SEM_TIMEOUT
                return
            raise c.WinError(c.get_last_error())
        status = 0x10002  # DBG_CONTINUE
        try:
            if event.kind == 3:  # CREATE_PROCESS_DEBUG_EVENT
                self.active.add(event.pid)
                if event.pid != proc.pid:
                    buf = c.create_unicode_buffer(32768)
                    n = _filename(event.data[0], buf, len(buf), 0)
                    path = Path(buf.value.removeprefix("\\\\?\\"))
                    if 0 < n < len(buf) and _system_console(path, event.data[1]):
                        diagnostics["system_console"] = True
                        return
                    if not 0 < n < len(buf) or path != self.image_host:
                        diagnostics["child_rejected"] = True
                        diagnostics["child_path_error"] = c.get_last_error() if not n else 0
                        diagnostics["child_kind"] = next((x for x in (
                            "codex.exe", "codex-code-mode-host.exe", "codex-exec-server.exe",
                            "cmd.exe", "git.exe", "conhost.exe", "powershell.exe", "pwsh.exe")
                            if Path(buf.value).name.lower() == x), "other")
                        _terminate(self.handle, 1)
                        raise UnsupportedCapability("Unexpected child of Codex image process")
                    diagnostics["image_host_verified"] = True
            elif event.kind == 5:
                self.active.discard(event.pid)
            elif event.kind == 1 and event.data[0] & 0xffffffff != 0x80000003:
                status = 0x80010001  # pass non-breakpoint exceptions to the application
        finally:
            if event.kind in (3, 6) and event.data[0]:
                _close(event.data[0])
            if not _continue(event.pid, event.tid, status):
                raise c.WinError(c.get_last_error())

    def stop_tree(self, proc, diagnostics):
        _terminate(self.handle, 1)
        deadline = time.monotonic() + 3
        while (self.active or proc.poll() is None) and time.monotonic() < deadline:
            try:
                self.pump(proc, diagnostics)
            except UnsupportedCapability:
                continue

    def __enter__(self):
        self.handle = _create(None, None)
        if not self.handle:
            raise c.WinError(c.get_last_error())
        limits = _Extended()
        limits.basic.flags = 0x2000 | 0x8  # KILL_ON_JOB_CLOSE | ACTIVE_PROCESS
        limits.basic.active = 2 if self.image_host else 1
        if not _limit(self.handle, 9, c.byref(limits), c.sizeof(limits)):
            error = c.WinError(c.get_last_error())
            _close(self.handle)
            raise error
        return self

    def start(self, process):
        if not _assign(self.handle, int(process._handle)):
            raise c.WinError(c.get_last_error())
        _resume_primary(process.pid)

    def __exit__(self, *exc):
        _close(self.handle)
