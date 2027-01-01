"""Windows native CLI discovery. Never execute a PATH shim to identify it."""
from contextlib import contextmanager
import ctypes as ct
import mmap
import os
from pathlib import Path
import re
from uuid import UUID

from .base import Unavailable


def identity(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class Executable(str):
    """Pin the file selected at discovery across preflight and actual launch."""
    def __new__(cls, path):
        instance = super().__new__(cls, str(path))
        instance.identity = identity(path)
        return instance


def _publisher(path, handle):
    """Get the signer of the chain actually validated by WinVerifyTrust, offline."""
    from ctypes import c_uint32 as DWORD, c_void_p as PTR, c_wchar_p as STR

    class File(ct.Structure):
        _fields_ = [("size", DWORD), ("path", STR), ("file", PTR), ("subject", PTR)]

    class Trust(ct.Structure):
        _fields_ = [("size", DWORD), ("policy", PTR), ("sip", PTR), ("ui", DWORD),
                    ("revocation", DWORD), ("choice", DWORD), ("file", PTR),
                    ("action", DWORD), ("state", PTR), ("url", STR), ("flags", DWORD),
                    ("context", DWORD), ("signature", PTR)]

    class ProviderCert(ct.Structure):
        _fields_ = [("size", DWORD), ("cert", PTR)]

    trust = ct.WinDLL("wintrust.dll", winmode=0x800)
    crypto = ct.WinDLL("crypt32.dll", winmode=0x800)
    policy = UUID("00aac56b-cd44-11d0-8cc2-00c04fc295ee").bytes_le
    file = File(ct.sizeof(File), str(path), handle)
    data = Trust(ct.sizeof(Trust), None, None, 2, 0, 1, ct.addressof(file), 1)
    data.flags = 0x1000  # WTD_CACHE_ONLY_URL_RETRIEVAL
    try:
        if trust.WinVerifyTrust(None, policy, ct.byref(data)) != 0 or not data.state:
            return None
        provider = trust.WTHelperProvDataFromStateData
        signer = trust.WTHelperGetProvSignerFromChain
        certificate = trust.WTHelperGetProvCertFromChain
        provider.restype = signer.restype = PTR
        certificate.restype = ct.POINTER(ProviderCert)
        chain = provider(PTR(data.state))
        leaf = chain and signer(PTR(chain), 0, 0, 0)
        entry = leaf and certificate(PTR(leaf), 0)
        if entry and entry.contents.cert:
            name = ct.create_unicode_buffer(256)
            # CERT_NAME_ATTR_TYPE, commonName
            if crypto.CertGetNameStringW(PTR(entry.contents.cert), 3, 0, b"2.5.4.3", name, len(name)):
                return name.value
    finally:
        data.action = 2  # WTD_STATEACTION_CLOSE
        trust.WinVerifyTrust(None, policy, ct.byref(data))


_PUBLISHERS = {"codex.exe": "OpenAI OpCo, LLC", "codex-code-mode-host.exe": "OpenAI OpCo, LLC",
               "copilot.exe": "GitHub, Inc.", "agy.exe": "Google LLC"}


def _matches_product(path):
    # Extra substitution guard after signature verification. Some standalone
    # binaries have no PE ProductName, and OpenAI signs both the CLI and host.
    label = {"codex.exe": b"codex-cli", "agy.exe": b"Antigravity CLI",
             "copilot.exe": "GitHub Copilot CLI".encode("utf-16le"),
             "codex-code-mode-host.exe": b"codex-code-mode-host"}[path.name]
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as image:
        return image.find(label) >= 0 and (path.name != "codex-code-mode-host.exe"
                                           or image.find(b"codex-cli") == -1)


@contextmanager
def verified(path, *, pinned=None):
    """Deny write/delete sharing while checking and running the signed binary."""
    import _winapi
    try:
        if (not path.is_absolute() or not re.fullmatch(r"[A-Za-z]:", path.drive)
                or path.name not in _PUBLISHERS or path.resolve(strict=True) != path
                or not path.is_file() or path.stat().st_nlink != 1):
            raise Unavailable("Unexpected CLI path or link. Reinstall the official Windows CLI.")
        handle = _winapi.CreateFile(str(path), 0x80000000, 1, 0, 3, 0, 0)
    except OSError:
        raise Unavailable(f"Cannot open {path.name}. Repair the official Windows installation.") from None
    try:
        try:
            if (_publisher(path, handle) != _PUBLISHERS[path.name] or path.resolve(strict=True) != path
                    or (pinned is None and not _matches_product(path))):
                raise Unavailable(f"Untrusted {path.name}. Check the official publisher signature.")
            if pinned is not None and identity(path) != pinned:
                raise Unavailable("CLI changed during verification. Check the installation and retry.")
        except (AttributeError, OSError, ValueError):
            raise Unavailable("Cannot verify the CLI publisher with Windows.") from None
        yield
    finally:
        _winapi.CloseHandle(handle)


def _locations(provider, local, roaming, home):
    if provider == "antigravity":
        yield local / "agy/bin/agy.exe"
        # The official installer also accepts --dir. Limit PATH candidates
        # to explicit user install roots, never follow arbitrary PATH entries.
        allowed = {local / "Programs/agy/bin", home / ".local/bin"}
        for entry in os.get_exec_path():
            if Path(entry) in allowed:
                yield Path(entry) / "agy.exe"
        return
    if provider == "codex":
        standalone = home / ".codex/packages/standalone"
        for link in (local / "Programs/OpenAI/Codex/bin/codex.exe",
                     standalone / "current/bin/codex.exe"):
            try:
                path = link.resolve(strict=True)
            except OSError:
                continue
            if path == link or (len(path.parents) >= 3 and path.parents[2] == standalone / "releases"
                    and re.fullmatch(r"\d+\.\d+\.\d+-x86_64-pc-windows-msvc", path.parents[1].name)
                    and path.parent.name == "bin" and path.name == "codex.exe"):
                yield path
    elif provider == "copilot":
        yield local / "GitHubCopilotCLI/copilot.exe"
    else:
        raise Unavailable("Unknown CLI provider")
    if roaming:
        modules = roaming / "npm/node_modules"
        package = "@openai/codex" if provider == "codex" else "@github/copilot"
        native = ("@openai/codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe"
                  if provider == "codex" else "@github/copilot-win32-x64/copilot.exe")
        yield modules / package / "node_modules" / native
        yield modules / native


def discover(provider):
    local = os.environ.get("LOCALAPPDATA")
    roaming = os.environ.get("APPDATA")
    if os.name != "nt" or not local:
        raise Unavailable("CLI isolation requires a local Windows profile")
    home = Path.home()
    for root in (Path(local), home):
        if not root.is_absolute() or not re.fullmatch(r"[A-Za-z]:", root.drive) or ".." in root.parts:
            raise Unavailable("CLI isolation requires a local Windows profile")
    # Enumerate approved locations directly, independent of PATH order or wrappers.
    for path in _locations(provider, Path(local), Path(roaming) if roaming else None, home):
        if re.fullmatch(r"[A-Za-z]:", path.drive) and path.is_file():
            with verified(path):
                return Executable(path)
    raise Unavailable(f"Cannot find {provider}. Install the official native Windows CLI for this user.")
