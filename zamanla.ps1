# Windows Görev Zamanlayıcı'ya Pazartesi, Çarşamba ve Cuma 05:00 görevi ekler.
$proje = $PSScriptRoot
$python = Join-Path $proje ".venv\Scripts\python.exe"
$eylem = New-ScheduledTaskAction -Execute $python -Argument "main.py" -WorkingDirectory $proje
$zaman = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Wednesday, Friday -At 05:00
$ayar = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 26)
Register-ScheduledTask -TaskName "LinkedIn Otomasyonu" -Action $eylem -Trigger $zaman -Settings $ayar -Force
