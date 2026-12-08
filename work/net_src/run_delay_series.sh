#!/bin/sh
# lagsim (no delay) vs lagsim+input delay 2, at several profiles.  Run from the project root.
cd "$(dirname "$0")/../.."
PY=tools/venv/Scripts/python.exe
G="C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\testgame_rel\LSW2_BH_release"
D="$G\PSP_GAME\SYSDIR"
for build in out_bh_delay_lagsim out_bh_lagsim; do
  for prof in ${PROFILES:-0,0,0 35,10,0 100,30,10}; do
    $PY tools/harness/coop.py kill > /dev/null 2>&1
    cp work/inject/$build/EBOOT.BIN work/inject/$build/BOOT.BIN "work/testgame_rel/LSW2_BH_release/PSP_GAME/SYSDIR/"
    $PY tools/harness/coop.py launch "$G" > /dev/null 2>&1
    echo "=== $build profile $prof"
    $PY work/net_src/coop_full_test.py work/inject/$build/blob_symbols.txt 2 lag=$prof 2>&1 | cut -c1-300
  done
done
$PY tools/harness/coop.py kill > /dev/null 2>&1
cp work/inject/out_bh/EBOOT.BIN work/inject/out_bh/BOOT.BIN "work/testgame_rel/LSW2_BH_release/PSP_GAME/SYSDIR/"
