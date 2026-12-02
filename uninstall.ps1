# Removes Air Alert Overlay (Windows).
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like '*alert_overlay.py*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1
Remove-Item (Join-Path $env:APPDATA 'AirAlertOverlay') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $env:LOCALAPPDATA 'AirAlertOverlay') -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Air Alert Overlay removed. (In SteamVR > Settings > Startup / Shutdown it may stay listed until SteamVR next starts.)"
