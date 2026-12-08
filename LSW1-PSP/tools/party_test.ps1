param([string[]]$Chars, [string]$Tag = "pt", [string]$Extra = "", [string]$Seq = "wait:30 start wait:3 start wait:3 start wait:12 stick:0,-1,0.8")
# For each character: pack all native LSW1 chars + Negotiations A, make it the first player, warp in, screenshot.
# -Extra: optional extra pack list file (name=path lines) applied last.
$root = (Split-Path -Parent $PSScriptRoot); Set-Location $root
$base = (Get-Content build\br_a_pairs.txt | Where-Object { $_ }) + (Get-Content build\lsw1native\pairs.txt | Where-Object { $_ })
if ($Extra) { $base += (Get-Content $Extra | Where-Object { $_ }) }
foreach ($c in $Chars) {
  python -I -c "s=open('build/lsw1_blockaderunner.txt','rb').read().decode('latin-1'); s=s.replace('character=\""QuiGonJinn\"",player','character=\""$c\"",player'); open('build/party_$c.txt','wb').write(s.encode('latin-1'))"
  $p = $base + "levels/episode_iv/blockaderunner/blockaderunner.txt=build/party_$c.txt"
  & tools\runtest2.ps1 -Pairs $p -Shot "build\shots\${Tag}_hub.png" | Out-Null
  python -I tools\warp.py 2 | Out-Null
  python -I tools\ppdbg.py seq $Seq | Out-Null
  & tools\winshot.ps1 -Out "build\shots\${Tag}_$c.png" | Out-Null
  "$c done"
}
