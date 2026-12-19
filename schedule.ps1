param([datetime]$Start = (Get-Date).Date.AddDays(1))
$ErrorActionPreference = 'Stop'
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$folder = $service.GetFolder('\')
$name = 'Price Monitor - 14 day pilot'
$task = $service.NewTask(0)
$task.RegistrationInfo.Description = 'Check stores at 08:00 IST and resume pending collection or delivery every five minutes until 09:00 IST.'
$task.Principal.UserId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$task.Principal.LogonType = 3
$task.Settings.MultipleInstances = 2
$task.Settings.StartWhenAvailable = $true
$task.Settings.DisallowStartIfOnBatteries = $false
$task.Settings.StopIfGoingOnBatteries = $false
$task.Settings.WakeToRun = $true
$task.Settings.ExecutionTimeLimit = 'PT4M'
$trigger = $task.Triggers.Create(2)
$trigger.StartBoundary = $Start.ToString('yyyy-MM-dd') + 'T08:00:00+05:30'
$trigger.EndBoundary = $Start.AddDays(13).ToString('yyyy-MM-dd') + 'T09:00:00+05:30'
$trigger.DaysInterval = 1
$trigger.Repetition.Interval = 'PT5M'
$trigger.Repetition.Duration = 'PT1H'
$action = $task.Actions.Create(0)
$action.Path = (Resolve-Path "$PSScriptRoot\.venv\Scripts\pythonw.exe").Path
$action.WorkingDirectory = $PSScriptRoot
$action.Arguments = '-m app.pilot --start ' + $Start.ToString('yyyy-MM-dd')
$registered = $folder.RegisterTaskDefinition($name, $task, 2, $task.Principal.UserId, $null, 3)
$registered | Select-Object Name, Enabled, NextRunTime
