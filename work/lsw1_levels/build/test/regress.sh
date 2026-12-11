cd "$(dirname "$0")/../../../.."; L=work/lsw1_levels/build/logs/regress.out; PY="tools/venv/Scripts/python.exe -u"; T=work/lsw1_levels/build/test; : > $L
kill_() { powershell -NoProfile -ExecutionPolicy Bypass -File $T/stopall.ps1 >/dev/null 2>&1; sleep 2; }
echo "== restart" >> $L; timeout 600 $PY $T/restart_all.py >> $L 2>&1; kill_
echo "== gloss" >> $L; timeout 500 $PY $T/check_gloss.py >> $L 2>&1; kill_
C=$(python -c "
import re; s=open('work/lsw1_levels/tools/check_level_end.py',encoding='utf8').read(); s=s[s.index('CASES = {'):]; n=re.findall(r\"^    '(\w+)': dict\",s,re.M); d='kashyyyk_d kashyyyk_d_fp kamino_e factory_g factory_g_fp cruiser_f cruiser_f_fp'.split(); print(' '.join(x for x in n if x not in d))")
echo "== endings $C" >> $L; timeout 3000 $PY work/lsw1_levels/tools/check_level_end.py $C >> $L 2>&1; kill_
echo "== sweep" >> $L; rm -f work/lsw1_levels/build/logs/sweep2.json; timeout 4000 $PY $T/sweep.py work/lsw1_levels/build/logs/sweep2.json >> $L 2>&1; kill_
echo REGRESSDONE >> $L
