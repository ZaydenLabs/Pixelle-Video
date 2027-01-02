@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Pixelle-Video - Zayden Labs Edition
set "ROOT=%~dp0"
set "PYTHON_HOME=%ROOT%python"
set "PIXELLE_VIDEO_ROOT=%ROOT%Pixelle-Video"
set "PLAYWRIGHT_BROWSERS_PATH=%ROOT%tools\playwright"
set "IMAGEIO_FFMPEG_EXE=%ROOT%tools\ffmpeg\bin\ffmpeg.exe"
set "FFMPEG_BINARY=%IMAGEIO_FFMPEG_EXE%"
set "PATH=%PYTHON_HOME%;%ROOT%tools\ffmpeg\bin;%PATH%"
set "PYTHONPATH="
set "PYTHONHOME="
if not exist "%PYTHON_HOME%\python.exe" goto incomplete
if not exist "%ROOT%runtime.json" goto incomplete
if not exist "%ROOT%first_run.py" goto incomplete
if not exist "%ROOT%Windows-terms.txt" goto incomplete
set "SYS=%SystemRoot%\System32"
if exist "%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe" set "SYS=%SystemRoot%\Sysnative"
"%SYS%\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; if (![Environment]::Is64BitProcess) {exit 1}; foreach ($dll in 'vcruntime140','vcruntime140_1','msvcp140','mfc140u') { $file=[IO.Path]::Combine([Environment]::SystemDirectory,$dll+'.dll'); $v=[Diagnostics.FileVersionInfo]::GetVersionInfo($file); if ([version]$v.FileVersion -lt [version]'14.51.36231.0') {exit 1}; $r=[IO.BinaryReader]::new([IO.File]::OpenRead($file)); try {$r.BaseStream.Position=60; $r.BaseStream.Position=$r.ReadInt32(); if ($r.ReadUInt32() -ne 17744 -or $r.ReadUInt16() -ne 34404) {exit 1}} finally {$r.Dispose()} }"
if errorlevel 1 goto needvc
if exist "%ROOT%.accepted-python31411" goto setup
type "%ROOT%Windows-terms.txt"
"%SYS%\choice.exe" /C YN /M "Do you agree to these Windows binary conditions for use and redistribution"
if errorlevel 2 exit /b 1
if not errorlevel 1 exit /b 1
echo Accepted>"%ROOT%.accepted-python31411"
:setup
echo Checking local video tools...
echo {STATUS}
"%PYTHON_HOME%\python.exe" -B -u -X utf8 "%ROOT%first_run.py"
if errorlevel 1 goto failed
if not exist "%IMAGEIO_FFMPEG_EXE%" goto incomplete
if not exist "%ROOT%tools\ffmpeg\bin\ffprobe.exe" goto incomplete
if not exist "%PIXELLE_VIDEO_ROOT%\web\app.py" goto incomplete
if not exist "%PLAYWRIGHT_BROWSERS_PATH%\chromium_headless_shell-{BROWSER_REVISION}\chrome-headless-shell-win64\chrome-headless-shell.exe" goto incomplete
pushd "%PIXELLE_VIDEO_ROOT%" || goto incomplete
echo Pixelle-Video - Zayden Labs Edition
echo Opening the local WebUI. Keep this window open. Press Ctrl+C to stop.
"%PYTHON_HOME%\python.exe" -B -m streamlit run "web\app.py" --server.address 127.0.0.1 --browser.serverAddress 127.0.0.1 --server.headless false --server.showEmailPrompt false --browser.gatherUsageStats false --server.fileWatcherType none
if errorlevel 1 goto failed
popd
exit /b 0

:failed
popd
echo Startup failed. Check the error above and Windows runtime requirements in README.txt.
pause
exit /b 1

:incomplete
echo Missing portable files. Extract the entire ZIP into a short writable local folder.
pause
exit /b 1

:needvc
echo Microsoft Visual C++ Redistributable (x64) is required to run Pixelle-Video.
echo Please install it from Microsoft's official website, then double-click start.bat again.
echo Use the latest x64 v14 runtime ^(tested minimum 14.51.36231^):
echo https://aka.ms/vc14/vc_redist.x64.exe
echo Older VS 2022 link: https://aka.ms/vs/17/release/vc_redist.x64.exe
echo If already installed, check Windows PowerShell availability or repair the runtime.
"%SYS%\choice.exe" /C YN /M "Open Microsoft's current x64 download in your browser"
if errorlevel 2 exit /b 1
if errorlevel 1 start "" "https://aka.ms/vc14/vc_redist.x64.exe"
exit /b 1
