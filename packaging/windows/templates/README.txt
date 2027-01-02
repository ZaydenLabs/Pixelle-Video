Pixelle-Video - Zayden Labs Edition v{DISTRIBUTION}
{STATUS}
Windows x64 portable | Upstream application version {VERSION}

Windows prerequisite
--------------------
Use the current Microsoft Visual C++ Redistributable x64 (v14).
https://aka.ms/vc14/vc_redist.x64.exe
The older https://aka.ms/vs/17/release/vc_redist.x64.exe may be below
our tested minimum 14.51.36231. Install or repair the current version
if prompted. Windows may require admin approval for Microsoft's installer.
Pixelle itself runs as a standard user. Windows PowerShell must be available.
Before use or redistribution, read and agree to Windows-terms.txt from
python/LICENSE.txt. If you disagree, do not use or distribute this build.
Keep these conditions with all copies and require downstream agreement.
Use one fresh extraction per user. Do not share an accepted installation.

Getting started
---------------
1. Download the Windows x64 ZIP from the trusted source provided by the
   maintainer. Verify it against SHA256SUMS.txt before opening it.
2. Extract the entire ZIP to a short, writable local folder on Windows 11
   x64. Allow at least 3 GB free plus space for videos. Avoid Program Files
   and network drives. Keep the folder path under 100 characters.
3. Open Pixelle and double-click start.bat. Keep the console open.
4. Read THIRD-PARTY-NOTICES.md and the provider terms. Enter Y once to
   download about 234 MB over HTTPS from GitHub (Gyan FFmpeg 9.1 with
   FFprobe) and Google (Chrome Headless Shell 145.0.7632.6). Decline to
   stop. The browser archive uses a maintainer-verified SHA256.
   Setup checks both archives and installs them in this folder only.
5. Wait for the WebUI to open. If necessary open the 127.0.0.1 address
   shown in the console in your default browser. No system Python, uv,
   FFmpeg, Playwright installation or administrator privileges are needed.
6. Open System Configuration and save your preferred text provider.
   Configure voice and media separately. Use only trusted local content.
7. In Quick Create enter a topic, select a template and voice, then start
   generation. Use a static template without an image service or configure
   an image provider for an illustrated video. Review the output.
   Stop with Ctrl+C in the console before moving or closing the package.

Beta limitations
----------------
Tested on a Windows 11 x64 development machine. A clean Windows VM test is
pending. Sample images and template thumbnails are omitted. For custom
preview input, replace resources/example.png with your own local file.
Remote fonts and backgrounds may be unavailable offline. No background music is bundled.

Optional AI providers
---------------------
Install only the native Windows CLIs you plan to use, under your own user
account. Sign in separately using the vendor's tools. Restart start.bat
after installation. The UI checks CLI compatibility. A PATH wrapper alone
is insufficient. CLI executables and account credentials are not included.

Codex CLI         https://developers.openai.com/codex/cli/
GitHub Copilot    https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli
Antigravity       https://antigravity.google/docs/cli/getting-started/

OpenAI-compatible API mode is also available. Codex Image Generation needs
a compatible Codex installation and account access. Edge TTS requires the
network. Provider calls can consume account allowances or incur charges.
Local startup does not imply offline generation.

Your files
----------
Pixelle-Video\config.yaml             Settings after saving, may contain keys
Pixelle-Video\output\<task>\final.mp4 Video and associated job directory
Pixelle-Video\output\<task>\codex-images.json   Saved Codex image plan

Keep these folders private. Back up complete job folders before upgrading.
Do not redistribute a used copy. Never expose the local server publicly.

Troubleshooting
---------------
Missing files or DLLs: verify the ZIP digest, extract again, and check
Windows security notifications. Do not disable security protections.
If a Microsoft VC++ runtime DLL is missing, consult Microsoft support for
the current x64 Visual C++ Redistributable. Do not download individual DLLs.
Connection error: check the console URL and close a previous instance.
Interrupted setup: run start.bat again. Partial files in .setup can resume.
A checksum error rejects the download. Retry with a reliable connection.
Close running copies before repair. Keep the package in a writable folder.
After setup, start.bat checks local tools without contacting a server.
Online services and some remote template assets still need the internet.
No background music is bundled. Add licensed files in Pixelle-Video\data\bgm.
Do not share the installed directory or its caches.
If reporting an error, redact paths, credentials, account details and prompts.

Credits and licenses
--------------------
Original project: https://github.com/ATH-MaaS/Pixelle-Video
Author: Pixelle.AI and upstream contributors. Copyright (C) 2025 AIDC-AI.
Independent fork: https://github.com/ZaydenLabs/Pixelle-Video
Support: https://github.com/ZaydenLabs/Pixelle-Video/issues
This edition is unofficial and independently maintained by Zayden Labs.

Read THIRD-PARTY-NOTICES.md and the notices folder before use or sharing.
See python\LICENSE.txt for the Windows-specific Microsoft conditions.
See Pixelle-Video\LICENSE and Pixelle-Video\NOTICE. Third-party components
have separate terms. See python\LICENSE.txt, package metadata and licenses
under python\Lib\site-packages, tools\ffmpeg\LICENSE*, and the browser's
LICENSE.headless_shell under tools\playwright. The FFmpeg build includes
GPL components. Installed tools are separate downloads. Do not redistribute
an installed folder, runtime cache or user configuration.
