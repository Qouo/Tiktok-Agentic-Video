@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where ffmpeg >nul 2>&1 || (echo FFmpeg is required on PATH. & pause & exit /b 1)
where ffprobe >nul 2>&1 || (echo FFprobe is required on PATH. & pause & exit /b 1)
py -3.10 setup_gpu.py
if errorlevel 1 goto failed
".venv\Scripts\python.exe" studio.py audition
if errorlevel 1 goto failed
".venv\Scripts\python.exe" studio.py render
if errorlevel 1 goto failed
echo Open the output folder to play the checked video.
start "" explorer "%~dp0out\gas_detour\kokoro"
exit /b 0
:failed
echo Setup or rendering stopped. The reason is printed above.
pause
exit /b 1
