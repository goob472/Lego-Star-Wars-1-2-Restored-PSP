param([string[]]$Pairs, [string]$Shot, [string]$Seq = "wait:15 start wait:4 cross wait:20")
$root = (Split-Path -Parent $PSScriptRoot)
Set-Location $root
Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false
Start-Sleep 2
Remove-Item "$root\emu\ppsspp\memstick\PSP\SYSTEM\FailedGraphicsBackends.txt" -ErrorAction SilentlyContinue
$Pairs | Set-Content -Encoding ascii build\pack_list.txt
python -I tools\pack.py build\textest\PSP_GAME\USRDIR\pspdat.dat "@build\pack_list.txt"
Start-Process -FilePath "$root\emu\ppsspp\PPSSPPWindows64.exe" -ArgumentList "`"$root\build\textest`""
Start-Sleep -Seconds 10
python -I tools\ppdbg.py seq $Seq
& "$root\tools\winshot.ps1" -Out $Shot
