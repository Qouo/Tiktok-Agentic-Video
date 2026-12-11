@echo off
setlocal
cd /d "%~dp0" || exit /b 1
gh auth status --hostname github.com >nul 2>&1
if errorlevel 1 gh auth login --hostname github.com --git-protocol https --web
if errorlevel 1 goto failed
py -3.10 fork_project.py
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Fork setup stopped. See the message above.
pause
exit /b 1
