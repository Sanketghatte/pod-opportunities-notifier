@echo off
cd /d "%~dp0"
echo Pushing pod-opportunities-notifier to https://github.com/Sanketghatte/pod-opportunities-notifier ...
git push -u origin main
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Sign-in needed for Sanketghatte. Opening GitHub browser login...
    git credential-manager github login --browser
    if %ERRORLEVEL% EQU 0 (
        git push -u origin main
    )
)
echo.
if %ERRORLEVEL% EQU 0 (
    echo Push succeeded! Next, add your 5 remaining secrets and run the workflow on GitHub.
) else (
    echo Push failed. Check the message above and try again.
)
pause
