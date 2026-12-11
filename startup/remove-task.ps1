$ErrorActionPreference = "Stop"
Stop-ScheduledTask -TaskName "ScreenshotRenamer" -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName "ScreenshotRenamer" -Confirm:$false
