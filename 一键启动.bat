@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
set "CRAAS_EXIT=%ERRORLEVEL%"
if /I "%~1"=="--no-browser" exit /b %CRAAS_EXIT%
echo.
pause
exit /b %CRAAS_EXIT%
