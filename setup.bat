@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_env.ps1"
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Setup stopped with an error.
    pause
    exit /b %ERRORLEVEL%
)
echo.
pause
