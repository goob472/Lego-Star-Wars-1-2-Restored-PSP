param([int[]]$Areas, [string]$Tag = "fall", [string]$Seq = "wait:12 start wait:3 start wait:8", [int]$Shots = 3, [int]$Gap = 4)
# Boot the already-packed build\textest, warp to each area, skip the intro, then take several screenshots
# (no pause menu) so falling/respawn loops are visible: build\shots\<Tag>_<area>_<k>.png
$root = (Split-Path -Parent $PSScriptRoot); Set-Location $root
foreach ($a in $Areas) {
  Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false
  Start-Sleep 2
  Start-Process -FilePath "$root\emu\ppsspp\PPSSPPWindows64.exe" -ArgumentList "`"$root\build\textest`""
  Start-Sleep -Seconds 25
  python -I tools\ppdbg.py seq "wait:15 start wait:4 cross wait:20" | Out-Null
  python -I tools\warp.py $a | Out-Null
  python -I tools\ppdbg.py seq $Seq | Out-Null
  for ($k = 0; $k -lt $Shots; $k++) {
    & tools\winshot.ps1 -Out "build\shots\${Tag}_${a}_$k.png" | Out-Null
    Start-Sleep $Gap
  }
  "$a done"
}
