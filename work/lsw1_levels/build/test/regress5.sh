cd "$(dirname "$0")/../../../.."; L=work/lsw1_levels/build/logs/regress5.out; PY="tools/venv/Scripts/python.exe -u"; T=work/lsw1_levels/build/test; : > $L
export SHOTDIR="${SHOTDIR:-$(cd "$(dirname "$0")" && pwd)/shots}"
kill_() { powershell -NoProfile -ExecutionPolicy Bypass -File $T/stopall.ps1 >/dev/null 2>&1; sleep 2; }
run() { echo "== $* $(date +%H:%M)" >> $L; timeout 900 $PY $T/"$@" >> $L 2>&1; echo "-- exit $?" >> $L; kill_; }
run check_ending.py 50 fast skip
run check_ending.py 52 fast skip
run check_ending_neg.py 180
run check_ending_neg.py 224
run check_ending_neg.py 265
run check_ending_neg.py 268
echo REGRESSDONE >> $L
