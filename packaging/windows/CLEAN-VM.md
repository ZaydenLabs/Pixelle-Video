# Windows x64 first-run and offline acceptance test

**Deferred for this Beta by maintainer decision.** The host runs Windows 11 Home Single Language build 26300. [Microsoft excludes Home from Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox). The host relocation test used an empty profile on a developer machine. A separate clean guest is still needed.

1. Use a disposable, licensed Windows 11 x64 VM with a normal local account, a default browser, at least 4 GB free disk and a clean snapshot. Record edition, build, architecture and preinstalled VC++ runtimes. Keep Windows security enabled. Do not preinstall dependencies.
2. Start disconnected. Later allow only the documented HTTPS download hosts through a restricted test network. Disable shared drives, clipboard, host integration and account sync. Attach a read-only data disc containing **only** the verified Beta candidate ZIP. No checkout, browser cache, config, credentials or user data. The example assumes drive D. Authenticate the expected digest separately.
3. In guest Windows PowerShell run the blocks below in order. Use a fresh snapshot for each run. Stop on errors. The fixed digest applies only to this private test.

```powershell
$ErrorActionPreference = 'Stop'
$zip = 'Pixelle-Video-Zayden-Labs-v0.2.0-beta.1-win64.zip'
$expected = 'c4673663f0e3aa99b58fb9093844792279ae07e72731d256677a08ff7c72f850'
$work = Join-Path $env:USERPROFILE 'PV test'
if (Test-Path -LiteralPath $work) { throw 'Use a fresh snapshot' }
New-Item -ItemType Directory -Path $work | Out-Null
Set-Location $work
Copy-Item -LiteralPath "D:\$zip" -Destination $work
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) { throw 'ZIP digest mismatch' }
Get-Command python,uv,ffmpeg,ffprobe,playwright,codex,copilot,agy -ErrorAction SilentlyContinue | Select-Object Name,Source
if (Test-Path "$env:LOCALAPPDATA\ms-playwright") { throw 'Browser cache present' }
Expand-Archive -LiteralPath $zip -DestinationPath $work
Rename-Item -LiteralPath .\Pixelle -NewName 'Moved package'
$root = Join-Path $work 'Moved package'
if (Test-Path "$root\tools") { throw 'Unexpected installed tools' }
if (Test-Path "$root\Pixelle-Video\bgm\default.mp3") { throw 'Bundled BGM' }
if (Get-ChildItem "$root\python" -Recurse -Include ffmpeg*.exe,ffprobe.exe,chrome-headless-shell.exe) { throw 'Bundled external binary' }
```

Record WindowsApps aliases without launching them. Reject a guest with actual tools installed. Check THIRD-PARTY-NOTICES.md and 23 notice texts. The candidate is private and must not be uploaded.

4. With the NIC disconnected, double-click **start.bat** in Explorer. Decline the prompt. Confirm no download or WebUI starts. Allow HTTPS to github.com, release-assets.githubusercontent.com, objects.githubusercontent.com and storage.googleapis.com. Run again and confirm once. Interrupt a download with Ctrl+C. Restart, confirm again and verify resume or a safe restart. Expect two verified components and automatic WebUI startup on 127.0.0.1. Keep the user unprivileged, with no agent installations or keys.
5. In Quick Create select an image template and Codex Image Generation. Change **Maximum images per job** to a distinct value and click **Save image settings**. Verify Pixelle-Video/config.yaml appears. Do not test a connection, prepare a plan or invoke generation. Stop the launcher with Ctrl+C and close the tab. Disconnect the NIC and run the next block in the same console.

```powershell
Rename-Item -LiteralPath $root -NewName 'Offline copy'
$root = Join-Path $work 'Offline copy'
$python = Join-Path $root 'python\python.exe'
$bin = Join-Path $root 'tools\ffmpeg\bin'
$env:PATH = "$root\python;$bin;$env:SystemRoot\System32"
$env:PIXELLE_VIDEO_ROOT = "$root\Pixelle-Video"
$env:PLAYWRIGHT_BROWSERS_PATH = "$root\tools\playwright"
$env:IMAGEIO_FFMPEG_EXE = "$bin\ffmpeg.exe"
$env:FFMPEG_BINARY = $env:IMAGEIO_FFMPEG_EXE
Set-Location $env:PIXELLE_VIDEO_ROOT
@'
import sys, os, imageio_ffmpeg, moviepy.config
from pathlib import Path
from pixelle_video.services.video import check_ffmpeg
assert sys.flags.isolated and sys.version_info[:3] == (3, 14, 11)
check_ffmpeg()
for binary in (imageio_ffmpeg.get_ffmpeg_exe(), moviepy.config.FFMPEG_BINARY):
    assert Path(binary).resolve() == Path(os.environ['FFMPEG_BINARY']).resolve()
from pixelle_video.services.llm_providers.cli_install import discover, Unavailable
from playwright.sync_api import sync_playwright
for name in ('codex','copilot','antigravity'):
    try:
        discover(name)
    except Unavailable:
        continue
    raise RuntimeError(name)
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport=dict(width=640, height=360))
    page.set_content('<body style="background:navy;color:white"><h1>Offline test</h1></body>')
    page.screenshot(path='../fixture.png')
    browser.close()
'@ | & $python -B -X utf8 -
if ($LASTEXITCODE) { throw 'CLI absence or fixture failed' }
Set-Location $root
foreach ($tool in 'ffmpeg','ffprobe') {
    & "$bin\$tool.exe" -version
    if ($LASTEXITCODE) { throw $tool }
}
& "$bin\ffmpeg.exe" -n -v error -loop 1 -i fixture.png -f lavfi -i sine=frequency=440:sample_rate=48000 -t 2 -c:v libx264 -pix_fmt yuv420p -c:a aac test.mp4
if ($LASTEXITCODE) { throw 'Encode failed' }
& "$bin\ffprobe.exe" -v error -show_entries stream=codec_name,width,height,duration -of csv test.mp4
if ($LASTEXITCODE) { throw 'Probe failed' }
& "$bin\ffmpeg.exe" -v error -xerror -i test.mp4 -map 0:v -map 0:a -f null -
if ($LASTEXITCODE) { throw 'Decode failed' }
```

Require both tools at 9.1, H.264 640×360 and AAC for approximately two seconds. View the local clip and confirm the label and tone. This exercises browser-to-encoder composition only. No production job, TTS, network or inference is involved.

6. From Explorer double-click `Offline copy\start.bat` while disconnected. Require no prompt, download, missing DLL or exception. Check the saved image count after reopening the same panel. Check all three CLI options report unavailable without blocking Quick Create. Use `Get-NetTCPConnection -State Listen -LocalPort PORT` with the printed port number. Require only 127.0.0.1. Stop this launcher and confirm the port closes.
7. Record ZIP digest, OS build, administrator status, startup times, download recovery, offline restart, saved value, CLI status and codec results. Redact paths and account details. Repeat on a fresh snapshot with each candidate's own verified digest. Keep the guest disposable and never share its installed directory.
