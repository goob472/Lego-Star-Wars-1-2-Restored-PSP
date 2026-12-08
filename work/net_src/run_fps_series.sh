#!/bin/sh
cd "$(dirname "$0")/../.."
PY=tools/venv/Scripts/python.exe
G="C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\testgame_rel\LSW2_BH_release"
for build in out_bh_lagsim_d2 out_bh_lagsim_d3 out_bh_lagsim_d4 out_bh_lagsim_smooth; do
  for prof in 35,10,0 35,10,10; do
    $PY tools/harness/coop.py kill > /dev/null 2>&1
    cp work/inject/$build/EBOOT.BIN work/inject/$build/BOOT.BIN "work/testgame_rel/LSW2_BH_release/PSP_GAME/SYSDIR/"
    $PY tools/harness/coop.py launch "$G" > /dev/null 2>&1
    echo "=== $build $prof"
    $PY work/net_src/crowd_sync_test.py work/inject/$build/blob_symbols.txt lag=$prof opt=1 2>&1 | grep -E "connected|fps" | cut -c1-90
  done
done
$PY tools/harness/coop.py kill > /dev/null 2>&1
