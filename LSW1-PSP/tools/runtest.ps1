param([string]$Scene = "levels/map/map/map.psc", [string]$File, [string]$Shot, [string]$Seq = "wait:15 start wait:4 cross wait:20")
# Packs $File as $Scene into the LSW2 PSP archive, boots it in PPSSPP, runs a button sequence, saves a screenshot.
$root = (Split-Path -Parent $PSScriptRoot)
Set-Location $root
Get-Process PPSSPPWindows64 -ErrorAction SilentlyContinue | Stop-Process -Confirm:$false
Start-Sleep 2
python -I -c "import sys; sys.path.insert(0,'tools'); from ttdat import TTDat,write_dat; d=TTDat('work/lsw2_pspdat.dat'); f={d.names[i]:d.raw(i) for i in range(len(d.entries))}; f['$Scene']=open(r'$File','rb').read(); write_dat('build/textest/PSP_GAME/USRDIR/pspdat.dat',f); print('packed')"
Start-Process -FilePath "$root\emu\ppsspp\PPSSPPWindows64.exe" -ArgumentList "`"$root\build\textest`""
Start-Sleep -Seconds 10
python -I tools\ppdbg.py seq $Seq
& "$root\tools\winshot.ps1" -Out $Shot
