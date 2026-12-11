cd "$(dirname "$0")/../../../.."; L=work/lsw1_levels/build/logs/sweep_lsw2.out; T=work/lsw1_levels/build/test
tools/venv/Scripts/python.exe -u $T/sweep_lsw2.py work/lsw1_levels/build/logs/sweep_lsw2.json 60 61 62 63 119 120 121 122 170 171 172 173 174 175 176 > $L 2>&1
powershell -NoProfile -ExecutionPolicy Bypass -File $T/stopall.ps1 >/dev/null 2>&1; echo SWEEPEND >> $L
