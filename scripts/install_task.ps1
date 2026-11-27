# Registers an hourly Windows Task Scheduler job (no console window); missed runs catch up when the PC wakes.
$root = Split-Path -Parent $PSScriptRoot
$py = (Get-Command python).Source
$pyw = Join-Path (Split-Path $py) "pythonw.exe"
if (Test-Path $pyw) { $py = $pyw }
$action = New-ScheduledTaskAction -Execute $py -Argument "-m smsfin run --root `"$root`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Hours 1)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "smsfin" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Installed. Runs hourly; logs in $root\logs\smsfin.log. Check health with doctor.bat."
