#!/bin/sh
# Runs the full co-op test on the lagsim build for several network profiles (one-way delay,jitter,loss/1000).
cd "$(dirname "$0")/../.."
PY=tools/venv/Scripts/python.exe
G="C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\testgame_rel\LSW2_BH_release"
for prof in "0,0,0" "35,10,0" "35,10,10" "100,30,10" "150,50,30"; do
  $PY tools/harness/coop.py kill > /dev/null 2>&1
  $PY tools/harness/coop.py launch "$G" > /dev/null 2>&1
  echo "=== profile $prof"
  $PY work/net_src/coop_full_test.py work/inject/out_bh_lagsim/blob_symbols.txt 2 lag=$prof 2>&1 | cut -c1-320
done
$PY tools/harness/coop.py kill > /dev/null 2>&1
