# Pixelle-Video — Zayden Labs Edition for Windows x64

This is the Windows builder for the independent [Zayden Labs fork](https://github.com/ZaydenLabs/Pixelle-Video) of [Pixelle-Video](https://github.com/ATH-MaaS/Pixelle-Video). The upstream authors and contributors built the original video engine and packaging system. See the repository LICENSE and NOTICE for copyright and attribution.

**Windows x64 Beta.** The Windows x64 distribution uses its own version 0.2.0-beta.1 and keeps application version 0.2.0. The reviewed browser pin applies only to the specific Beta target. See the [release checks](RELEASE-REVIEW.md). A clean Windows VM test is deferred for this Beta.

See the [release gates and third-party inventory](RELEASE-REVIEW.md) and the [offline clean VM procedure](CLEAN-VM.md) before preparing a distribution.

## Build host

Use Windows x64, Git, standard x64 CPython 3.14 (not free-threaded), PyYAML 6+, and uv 0.14.0 with support for hashed build constraints. Use a trusted local checkout with a short path, a clean runtime tree and at least 5 GB of free disk space. The first real build requires network access. End users do not need those build tools.

Run these PowerShell commands from the repository root. If you already have a compatible project environment containing PyYAML, use its Python instead of setting up a separate environment.

```powershell
uv venv --python 3.14 .venv
uv pip install --python .venv\Scripts\python.exe -r packaging\windows\requirements.txt
```

Run the setup commands **only on a fresh clone without an existing .venv**. For offline packaging tests on a prepared build host, use:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s packaging\windows -p "*_test.py"
```

## Local evaluation with the January 2027 browser comparison

Only use this option if you explicitly accept the local trust-on-first-use (TOFU) record for this exact build. It is not a release pin.

```powershell
.\.venv\Scripts\python.exe -B packaging\windows\build.py --local-browser-tofu --output packaging\windows\dist\phase4
```

- Playwright 1.58.0 selected revision 1208. The independently installed shell reported 145.0.7632.6. The [official version manifest](https://googlechromelabs.github.io/chrome-for-testing/145.0.7632.6.json) identifies the [Windows x64 ZIP](https://storage.googleapis.com/chrome-for-testing-public/145.0.7632.6/win64/chrome-headless-shell-win64.zip).
- [Google Storage metadata](https://storage.googleapis.com/storage/v1/b/chrome-for-testing-public/o/145.0.7632.6%2Fwin64%2Fchrome-headless-shell-win64.zip) matched the HTTPS download's generation 1768364909668034, size 114056639 bytes, MD5 `C7A/EXVw6y5PT2O7YmfJ0w==` and CRC32C `uxKNtg==`. No publisher SHA-256 was found. Windows reported no Authenticode signatures on the shell executable or four DLLs.
- Locally computed ZIP SHA-256: `839500db9e1b0865961ce8b05134ba3d3d71b82be5dec236d6c87ecd93e082cd`. All 290 relative names and file SHA-256 values matched the prior Playwright installation. This corroborates the extracted files, not the ZIP's independent provenance. Both installations can ultimately share the same supplier.
- Local mode checks the exact ZIP hash and the SHA-256 of the sorted file manifest against that previous installation before use. Each manifest record is a lowercase file digest, two spaces, a slash-separated path relative to the revision directory and an LF, encoded in UTF-8. The output has a `-local-test` suffix and an explicit warning inside README.txt. Do not distribute it or use its digest to fill the release pin.

## Notice inputs

Commit the reviewed files under [notices/](notices/), the packaging-local .gitattributes, [notices.json](notices.json) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) together. The manifest pins raw source bytes. On upgrades, verify publisher tags and version-specific license changes before updating any digest. The builder checks the staged versions and notice hashes. Never commit installed tools, caches, output ZIPs, generated runtime.json, logs or test profiles.

## Final Windows Beta

~~~powershell
.\.venv\Scripts\python.exe -B -X utf8 packaging\windows\build.py --final-beta --output packaging\windows\dist\releases\v0.2.0-beta.1\final
~~~

Use a fresh output directory. The builder uses binary-assets.csv as a pre-change hash allowlist for six standalone Microsoft libraries and 30 unsigned dependent files. Preserve this input manifest. It removes these libraries only in staging and restores the system import name for NumPy, pandas and PyArrow. Keep the system runtime check, Windows-terms.txt and the first-launch agreement with the package. Generate SHA256SUMS.txt and release notes for the tested ZIP. Do not redistribute a configured folder.

## Historical Windows Beta candidate

```powershell
.\.venv\Scripts\python.exe -B -X utf8 packaging\windows\build.py --beta-candidate --output packaging\windows\dist\releases\v0.2.0-beta.1
```

The dedicated mode checks [browser-pin.json](config/browser-pin.json) against the exact Playwright, browser, platform, URL, size, archive digest and extracted tree. See [verification evidence](RELEASE-REVIEW.md#browser-trust-and-delivery-choice). It rejects a custom configuration, command-line hash override or local TOFU mode. The default browser digest remains unset in YAML. The older development commands cannot certify a release. Test the actual ZIP before drafting release notes or supplying its digest.

The temporary work directory stays short under packaging/windows/dist. Use a destination on the same volume. The builder refuses to overwrite existing artifacts. The README and launcher identify this artifact as internal. Do not relabel or upload it. A cleared distribution needs its own reviewed build and retest.

## What goes into the ZIP

The archive uses the short root `Pixelle/`. The builder limits member paths to 158 UTF-16 code units. Extract into a short writable folder to leave room for Windows path limits and files created at runtime.

- **Application.** Git supplies committed files at HEAD. A runtime allowlist keeps Python modules, UI locales, HTML and SVG templates, workflows, FAQ files, example configuration, project metadata, LICENSE and NOTICE. The builder strips the upstream hardcoded DashScope upload credential default from the packaged copy of `image_processor.py` only. That upload path requires the user's own credentials. Review any other credential warning and remove the underlying exposure before packaging. Treat any real exposed key as compromised and rotate it separately.
- **Python.** [Embedded CPython 3.14.11 x64](https://www.python.org/downloads/release/python-31411/) uses relative entries in its versioned `._pth`. The application resides next to the Python directory. The build host's interpreter, virtual environment and editable project installation are excluded.
- **Packages.** [uv export](https://docs.astral.sh/uv/reference/cli/#uv-export) checks uv.lock without rewriting it. Production dependencies retain version pins, markers and hashes. uv installs to an isolated Windows x64 target matching the embedded Python version. The builder copies that target into the runtime, excluding generated console launchers, bytecode and TLS test fixtures in Tornado and future/backports and the imageio-ffmpeg executable. MoviePy 1.0.3 is an sdist. [Build constraints](config/build-constraints.txt) pin the isolated build tools to verified PyPI wheels for [setuptools](https://pypi.org/pypi/setuptools/80.9.0/json) and [wheel](https://pypi.org/pypi/wheel/0.45.1/json). Missing build hashes are fatal. Do not relax hash checks to get past a failed installation.
- **Media.** [Gyan FFmpeg 9.1 essentials](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) is pinned by the release asset digest. The first run installs the full verified archive locally. The launcher sets PATH, FFMPEG_BINARY and IMAGEIO_FFMPEG_EXE for this process only. The builder checks FFmpeg, FFprobe, libx264 and AAC.
- **Browser.** Playwright 1.58.0 expects Chrome Headless Shell 145.0.7632.6, revision 1208. The builder verifies the driver manifest. Setup places the extracted archive under `tools/playwright/chromium_headless_shell-1208`. This supports the current [headless launch without a channel](https://playwright.dev/python/docs/browsers). A future headed workflow would require a different browser package. No developer browser cache is copied.
- **Launcher.** `start.bat` sets local paths, starts Streamlit on 127.0.0.1 and asks it to open the default browser. Users install and authenticate Codex, Copilot or Antigravity separately if desired. Neither the builder nor the launcher provisions agents or modifies their settings.

Downloads require validated HTTPS and pinned SHA-256, including archive cache hits under `packaging/windows/.cache`. The build uses a private uv cache under that directory, with package and build dependency hash requirements enabled. Keep it writable only by trusted build users. A runtime archive mismatch aborts the build. Inspect and quarantine the offending entry manually. Only the builder's own temporary workspace is automatically cleaned up. Staging validation checks tracked payload hashes, links, forbidden files and development paths. ZIP checksums cover the final compressed bytes.

## Acceptance and redistribution

Before creating a ZIP the builder relocates staging to a folder with spaces, checks imports, runtime versions and paths, and launches the packaged browser to verify an in-memory HTML screenshot. It does not submit prompts or render a video. The offline unit tests simulate these boundaries. They do not replace a real build.

For follow-up validation, verify the ZIP digest and extract it twice into different writable folders on a clean Windows 11 x64 VM without Python, uv, FFmpeg, Playwright caches or agents, and launch by double-click. Check missing DLLs, browser opening, loopback binding, template previews, output paths and startup without CLI credentials. Check signed CLI discovery on a separate configured machine. Inspect the extracted contents and licenses before distribution.

Keep Python, Playwright, Node, native library, asset and application notices. Check direct acquisition terms for both external archives. Never redistribute a used folder, installed tools or setup cache. Reassess GPL source delivery if hosting or bundling FFmpeg. See the [release gates](RELEASE-REVIEW.md).

## Phase 4 setup

Build from the repository root with the mode matching your test. Choose a fresh output directory for each run. The builder still validates the pinned external archives, imports, encoders and screenshot on a temporary staging tree. It records the SHA-256 of each tested file tree in `runtime.json` and embeds the manifest digest in `first_run.py`. ZIP creation omits the entire tools tree. The imageio-ffmpeg library stays installed. Its private EXE and the unverified music track are excluded. Use the ZIP checksum from a trusted channel before running any script.

Extract locally and double-click `start.bat`. Type Y once. Allow outbound HTTPS to the [pinned Gyan release](https://github.com/GyanD/codexffmpeg/releases/tag/9.1), its GitHub asset hosts and [Google storage](https://storage.googleapis.com/chrome-for-testing-public/145.0.7632.6/win64/chrome-headless-shell-win64.zip). See [exact pins and sizes](config/build_config.yaml). First use needs up to 233,523,858 archive bytes plus protocol overhead. Keep at least 1 GB free after extraction. Runtime files stay in local `tools/ffmpeg` and `tools/playwright`. No machine configuration is needed.

The setup lock prevents concurrent writers. An interrupted transfer leaves a hash-named file in `.setup`. Relaunch to resume. Only an exact byte range can append. A full response restarts the affected file and an invalid range triggers a fresh request. A hash mismatch discards the bad file and stops. Check connectivity, disk space and proxy policy before retrying. Extraction occurs in a fresh temporary directory and installation requires a full tree match. Repairs preserve replaced directories as `.previous`. Close running sessions and move previous backups aside before another repair. Do not add personal files to tools.

Subsequent launches hash the local trees without checking for updates. Playwright's host validation marker is ignored. Local WebUI startup and packaged rendering tools work without internet after setup. Agent services, remote assets, APIs and Edge TTS may require internet. Users can add licensed music under `Pixelle-Video/data/bgm`. The developer cache is never used by the launcher.
