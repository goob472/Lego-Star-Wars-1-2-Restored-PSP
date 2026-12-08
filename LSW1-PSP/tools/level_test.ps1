param([int[]]$Areas, [string]$Tag = "lv", [switch]$NoPack, [string]$Extra = "",
      [string]$Seq = "wait:12 start wait:3 start wait:3 start wait:15")
# Pack the full LSW1 port once (characters + text + levels, EBOOT with all patches), then for each area index:
# boot PPSSPP, warp to the area, run the input sequence, screenshot -> build\shots\<Tag>_<area>.png
$root = (Split-Path -Parent $PSScriptRoot); Set-Location $root
Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false; Start-Sleep 2
if (-not $NoPack) {
  python -I tools\pack.py build\textest\PSP_GAME\USRDIR\pspdat.dat "@build\lsw1native\pairs.txt" "@build\lsw1text\pairs.txt" "@build\lsw1levels\pairs.txt" $(if ($Extra) { "@$Extra" })
  Copy-Item build\eboot_lsw1_levels.bin build\textest\PSP_GAME\SYSDIR\EBOOT.BIN -Force
  python -I -c "import sys;sys.path.insert(0,'tools');import build_lsw1;build_lsw1.install_disc_files('build/textest/PSP_GAME/USRDIR')"
}
foreach ($a in $Areas) {
  Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Force -Confirm:$false
  Start-Sleep 2
  Remove-Item "$root\emu\ppsspp\memstick\PSP\SYSTEM\FailedGraphicsBackends.txt" -ErrorAction SilentlyContinue
  Start-Process -FilePath "$root\emu\ppsspp\PPSSPPWindows64.exe" -ArgumentList "`"$root\build\textest`""
  Start-Sleep -Seconds 25
  python -I tools\ppdbg.py seq "wait:15 start wait:4 cross wait:20" | Out-Null
  python -I tools\warp.py $a | Out-Null
  python -I tools\ppdbg.py seq $Seq | Out-Null
  & tools\winshot.ps1 -Out "build\shots\${Tag}_$a.png" | Out-Null
  "$a done"
}

