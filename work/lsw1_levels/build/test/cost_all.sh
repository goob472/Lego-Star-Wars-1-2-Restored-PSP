cd "$(dirname "$0")/../../../.."
timeout 3400 tools/venv/Scripts/python.exe -u work/lsw1_levels/build/test/cost.py $(cat work/lsw1_levels/build/logs/arealist.txt) 20 22 33 34 45 64 70 78 88 98 108 118 > work/lsw1_levels/build/logs/cost_all.out 2>&1
echo COSTDONE >> work/lsw1_levels/build/logs/cost_all.out
