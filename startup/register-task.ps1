param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$Config
)
$ErrorActionPreference = "Stop"
if (-not [IO.Path]::IsPathRooted($Executable) -or -not [IO.Path]::IsPathRooted($Config)) {
    throw "Executable and Config must be absolute paths."
}
$Executable = (Resolve-Path -LiteralPath $Executable).Path
$Config = (Resolve-Path -LiteralPath $Config).Path
if ($Config.Contains('"')) { throw "Config path cannot contain quotes." }
$User = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$Action = New-ScheduledTaskAction -Execute $Executable -Argument ('--config "' + $Config + '" watch')
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $User
$Principal = New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "ScreenshotRenamer" -Action $Action -Trigger $Trigger -Principal $Principal -Settings $Settings
