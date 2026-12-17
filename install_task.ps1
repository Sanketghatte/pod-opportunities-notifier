param(
    [int]$IntervalMinutes = 15,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$TaskName = "PodNonEligibleNotifier"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonW = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
$PythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$MonitorScript = Join-Path $ProjectRoot "monitor.py"

if ($Uninstall) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "Removed scheduled task '$TaskName'."
    } else {
        Write-Host "Scheduled task '$TaskName' was not registered."
    }
    exit 0
}

$EnvFile = Join-Path $ProjectRoot ".env"
if (Test-Path $EnvFile) {
    $envLine = Get-Content $EnvFile | Where-Object { $_ -match '^CHECK_INTERVAL_MINUTES=(\d+)' } | Select-Object -First 1
    if ($envLine -and -not $PSBoundParameters.ContainsKey("IntervalMinutes")) {
        $IntervalMinutes = [int]($Matches[1])
    }
}

$Runner = if (Test-Path $PythonW) { $PythonW } else { $PythonExe }
if (-not (Test-Path $Runner)) {
    throw "Virtual environment Python not found at $Runner. Create .venv first."
}

$Action = New-ScheduledTaskAction `
    -Execute $Runner `
    -Argument "`"$MonitorScript`"" `
    -WorkingDirectory $ProjectRoot

$Trigger = New-ScheduledTaskTrigger `
    -Once `
    -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)

$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Checks MIT-ADT Pod.ai Non-Eligible opportunities and sends email alerts for new drives." `
    -Force | Out-Null

Write-Host "Scheduled task '$TaskName' registered to run silently every $IntervalMinutes minute(s)."
Write-Host "Logs will be written to: $(Join-Path $ProjectRoot 'logs\notifier.log')"
