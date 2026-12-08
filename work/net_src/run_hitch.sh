#!/bin/sh
cd "$(dirname "$0")/../.."
PY=tools/venv/Scripts/python.exe
G="C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\testgame_rel\LSW2_BH_release"
cp work/inject/out_bh_lagsim/EBOOT.BIN work/inject/out_bh_lagsim/BOOT.BIN "work/testgame_rel/LSW2_BH_release/PSP_GAME/SYSDIR/"
for prof in ${PROFS:-35,10,10 35,10,5}; do for sm in ${SMS:-0 1}; do
  $PY tools/harness/coop.py kill > /dev/null 2>&1; $PY tools/harness/coop.py launch "$G" > /dev/null 2>&1
  echo "=== lag $prof smooth $sm (4 frames)"
  $PY work/net_src/crowd_sync_test.py work/inject/out_bh_lagsim/blob_symbols.txt lag=$prof opt=3 smooth=$sm 2>&1 | grep -E "connected|fps" | sed 's/ chars.*frames\/hitches/ frames\/hitches/' | cut -c1-200
done; done
$PY tools/harness/coop.py kill > /dev/null 2>&1
