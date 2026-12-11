#!/bin/sh
# Full regression of both games (what was run by hand before each release), one emulator at a time, normal speed.
#   sh work/lsw1_levels/build/test/regress_all.sh [part ...]    parts: sweep ends lsw2 rest coop   (default: all)
# PY = the Python to use (default: tools/venv on Windows, tools/venv-mac on a Mac). Logs: work/lsw1_levels/build/logs/regr_*.out
# Known: kamino_c (244) is always flagged by the sweep (the player walks on into 245, whose pickups are then counted).
cd "$(dirname "$0")/../../../.."; P="$PWD"; L="$P/work/lsw1_levels/build/logs"; T="$P/work/lsw1_levels/build/test"; mkdir -p "$L"
if [ -z "$PY" ]; then [ -x tools/venv/Scripts/python.exe ] && PY="$P/tools/venv/Scripts/python.exe" || PY="$P/tools/venv-mac/bin/python"; fi
export PYTHONIOENCODING=utf-8 SHOTDIR="${SHOTDIR:-$T/shots}"; mkdir -p "$SHOTDIR"
PARTS="${*:-sweep ends lsw2 rest}"   # coop: on request (two emulators; set aside 2026-12-11)
clean() { "$PY" "$P/tools/harness/killmine.py" >/dev/null 2>&1; sleep 4; }
run() { n=$1; shift; echo "=== $n"; (cd "$T" && timeout 420 "$PY" -u "$@" > "$L/regr_$n.out" 2>&1); echo "exit $?"
        grep -a "RESULT\|RUN\|EXC\|Traceback\|WRONG\|FAIL" "$L/regr_$n.out" | cut -c1-260 | tail -6; clean; }
for part in $PARTS; do case $part in
  sweep) rm -f "$L/regr_sweep.json"; (cd "$T" && "$PY" -u sweep.py "$L/regr_sweep.json" > "$L/regr_sweep.out" 2>&1); echo "SWEEP LSW1 $(tail -1 "$L/regr_sweep.out" | cut -c1-900)"; clean;;
  ends)  (cd "$P/work/lsw1_levels/tools" && "$PY" -u check_level_end.py > "$L/regr_ends.out" 2>&1); echo "LEVEL ENDS $(tail -1 "$L/regr_ends.out" | cut -c1-700)"; clean;;
  lsw2)  rm -f "$L/regr_lsw2.json"; (cd "$T" && "$PY" -u sweep_lsw2.py "$L/regr_lsw2.json" 60 61 62 63 119 120 121 122 170 171 172 173 174 175 176 > "$L/regr_lsw2.out" 2>&1)
         echo "SWEEP LSW2 $(tail -1 "$L/regr_lsw2.out" | cut -c1-700)"; clean;;
  rest)  for a in 60 62 119 121 170 172 174; do run bonus$a realwarp.py $a -1 1; done
         run shop shop_save.py; run pages shop_pages.py; run targets targets_diner.py; run hover yoda_hover.py 243
         run status status_pages.py; run kits kits_diner.py; run skits status_kits.py; run slsw2 status_lsw2.py; run info diner_info.py
         run story_1 story_only.py door_to_E1_04 1 start; run icons ship_icons.py; run grid grid_pages.py diner; run gridc grid_pages.py cantina; run crowd crowd.py;;
  coop)  for t in coop_diner.py coop_grid.py; do echo "=== $t"; G="$P/work/testgame/LSW2_LSW1_levels"
           (COOP_GAME="$G" timeout 100 "$PY" tools/harness/coop.py launch "$G"; sleep 25
            timeout 330 "$PY" -u "$T/$t" "$SHOTDIR/coop" > "$L/regr_$t.out" 2>&1); grep -a "RESULT\|TIMEOUT\|Traceback\|WRONG" "$L/regr_$t.out" | cut -c1-300; clean; done;;
esac; done
echo "REGRESSION DONE"
