param([int[]]$Areas, [string]$Tag = "ab", [string]$Pairs = "", [string]$Seq = "wait:12")
# A/B converter test on pure LSW2: original BOOT + original pspdat.dat, plus optional replacement pairs
# (e.g. a PS2->PSP converted scene over the native PSP one). Warp to each area, screenshot build\shots\<Tag>_<area>.png
$root = (Split-Path -Parent $PSScriptRoot); Set-Location $root
Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false; Start-Sleep 2
if ($Pairs) { python -I tools\pack.py build\textest\PSP_GAME\USRDIR\pspdat.dat "@$Pairs" }
else { python -I tools\pack.py build\textest\PSP_GAME\USRDIR\pspdat.dat }
Copy-Item work\lsw2_psp_boot.bin build\textest\PSP_GAME\SYSDIR\EBOOT.BIN -Force
foreach ($a in $Areas) {
  Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false
  Start-Sleep 2
  Start-Process -FilePath "$root\emu\ppsspp\PPSSPPWindows64.exe" -ArgumentList "`"$root\build\textest`""
  Start-Sleep -Seconds 25
  python -I tools\ppdbg.py seq "wait:15 start wait:4 cross wait:20" | Out-Null
  python -I tools\warp.py $a | Out-Null
  python -I tools\ppdbg.py seq $Seq | Out-Null
  & tools\winshot.ps1 -Out "build\shots\${Tag}_$a.png" | Out-Null
  "$a done"
}
