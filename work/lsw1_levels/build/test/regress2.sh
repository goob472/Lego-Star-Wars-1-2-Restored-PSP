cd "$(dirname "$0")/../../../.."; L=work/lsw1_levels/build/logs/regress2.out; PY="tools/venv/Scripts/python.exe -u"; T=work/lsw1_levels/build/test; : > $L
kill_() { powershell -NoProfile -ExecutionPolicy Bypass -File $T/stopall.ps1 >/dev/null 2>&1; sleep 2; }
for t in check_ship_att check_pod_touch audit_pod_bank newfeat check_fsparkle check_statusmenu check_ending check_ending_neg check_pause_diner "check_bounty 1" check_boulder audit_pod2_sniperbolt audit_setpiece_kamino_e audit_setpiece_palpatine audit_jedib_onlyplayers audit_veh_facing check_pod_doors; do
  set -- $t; f=$T/$1.py; [ -f $f ] || f=work/lsw1_levels/pending/audit/tests/$1.py; [ -f $f ] || { echo "== $t missing" >> $L; continue; }
  shift; echo "== $t $(date +%H:%M)" >> $L; timeout 900 $PY $f "$@" >> $L 2>&1; echo "-- exit $?" >> $L; kill_
done
echo REGRESSDONE >> $L
