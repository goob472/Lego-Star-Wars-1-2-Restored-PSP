cd "$(dirname "$0")/../../../.."; L=work/lsw1_levels/build/logs/regress3.out; PY="tools/venv/Scripts/python.exe -u"; T=work/lsw1_levels/build/test; : > $L
kill_() { powershell -NoProfile -ExecutionPolicy Bypass -File $T/stopall.ps1 >/dev/null 2>&1; sleep 2; }
export SHOTDIR="${SHOTDIR:-$(cd "$(dirname "$0")" && pwd)/shots}"
run() { echo "== $* $(date +%H:%M)" >> $L; timeout 1500 $PY $T/"$@" >> $L 2>&1; echo "-- exit $?" >> $L; kill_; }
run restart_all.py cd
run check_gloss.py $(seq 197 292)
run check_ending.py 32
run check_ending.py 29 fast
run check_ending.py 30 fast
run check_ending.py 31 fast
echo REGRESSDONE >> $L
