cd "$(dirname "$0")/../../../.."; L=work/lsw1_levels/build/logs/regress4.out; PY="tools/venv/Scripts/python.exe -u"; T=work/lsw1_levels/build/test; : > $L
kill_() { powershell -NoProfile -ExecutionPolicy Bypass -File $T/stopall.ps1 >/dev/null 2>&1; sleep 2; }
export SHOTDIR="${SHOTDIR:-$(cd "$(dirname "$0")" && pwd)/shots}"
run() { echo "== $* $(date +%H:%M)" >> $L; timeout 1500 $PY $T/"$@" >> $L 2>&1; echo "-- exit $?" >> $L; kill_; }
run restart_all.py cd
run check_gloss.py 200 201 210 213 219 220 221 226 228 229 230 231 232 233 236 238 239 246 248 250 253 257 260 262 263 264 265 266 267 269 272 273 274 275 276
run p1_face.py
run audit_setpiece_kamino_e.py
for m in 2 3 4 5 6 7 8 9 10; do run check_bounty.py $m; done
echo REGRESSDONE >> $L
