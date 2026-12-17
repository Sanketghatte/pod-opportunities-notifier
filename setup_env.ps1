$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$MonitorScript = Join-Path $ProjectRoot "monitor.py"
$EnvFile = Join-Path $ProjectRoot ".env"

if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment not found at $PythonExe"
}

Write-Host ""
Write-Host "=== MIT-ADT Pod.ai Non-Eligible Email Notifier Setup ===" -ForegroundColor Cyan
Write-Host "For Gmail, generate a 16-character App Password at: https://myaccount.google.com/apppasswords"
Write-Host ""

$SmtpUser = Read-Host "Enter your sender Gmail address (e.g. name@gmail.com)"
$SecurePass = Read-Host "Enter your 16-character Gmail App Password (input hidden)" -AsSecureString
$Bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePass)
$SmtpPass = ([System.Runtime.InteropServices.Marshal]::PtrToStringAuto($Bstr)) -replace '\s+', ''
[System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Bstr)

$EmailTo = Read-Host "Enter recipient email (press Enter to use $SmtpUser)"
if ([string]::IsNullOrWhiteSpace($EmailTo)) { $EmailTo = $SmtpUser }

$Interval = Read-Host "Check interval in minutes (press Enter for 15)"
if ([string]::IsNullOrWhiteSpace($Interval)) { $Interval = "15" }

$BrowserChannel = Read-Host "Browser to use: msedge or chrome (press Enter for msedge)"
if ([string]::IsNullOrWhiteSpace($BrowserChannel)) { $BrowserChannel = "msedge" }

$EnvContent = @"
POD_PORTAL_URL=https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2
BROWSER_CHANNEL=$BrowserChannel
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=$SmtpUser
SMTP_PASSWORD=$SmtpPass
EMAIL_TO=$EmailTo
POD_EMAIL=
POD_PASSWORD=
CHECK_INTERVAL_MINUTES=$Interval
"@

Set-Content -Path $EnvFile -Value $EnvContent -Encoding UTF8
Write-Host ""
Write-Host "Saved .env configuration." -ForegroundColor Green

Write-Host "Step 1/4: Sending test email..." -ForegroundColor Yellow
& $PythonExe $MonitorScript --test-email
if ($LASTEXITCODE -ne 0) {
    throw "Test email failed. Verify your Gmail address and 16-character App Password in .env, then re-run setup_env.ps1."
}

Write-Host ""
Write-Host "Step 2/4: Opening browser to sign into MIT-ADT Pod.ai..." -ForegroundColor Yellow
& $PythonExe $MonitorScript --login
if ($LASTEXITCODE -ne 0) {
    throw "Pod.ai login did not complete. Re-run setup_env.ps1 or `python monitor.py --login`."
}

Write-Host ""
Write-Host "Step 3/4: Saving current Non-Eligible companies as baseline..." -ForegroundColor Yellow
& $PythonExe $MonitorScript --init
if ($LASTEXITCODE -ne 0) {
    throw "Baseline initialization failed. Check logs\notifier.log for details."
}

$SendSample = Read-Host "Send a sample alert email for the latest Non-Eligible company so you can verify formatting? (y/N)"
if ($SendSample -match '^(y|yes)$') {
    & $PythonExe $MonitorScript --send-latest
    if ($LASTEXITCODE -ne 0) {
        throw "Sample alert failed. Check logs\notifier.log for details."
    }
}

Write-Host ""
$Schedule = Read-Host "Step 4/4: Register background Windows Task Scheduler job every $Interval minutes? (Y/n)"
if ($Schedule -notmatch '^(n|no)$') {
    & (Join-Path $ProjectRoot "install_task.ps1") -IntervalMinutes ([int]$Interval)
}

Write-Host ""
Write-Host "All set! You will now receive emails whenever a new company enters the Non Eligible section." -ForegroundColor Green
