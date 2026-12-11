cd "$(dirname "$0")/../../../.."
for t in audit_pod2_seb_creature audit_jedib_onlyplayers audit_pod2_rivalput audit_pod2_sniperbolt audit_pod_mine_scene audit_pod_sockdist audit_setpiece_kamino_e audit_setpiece_palpatine audit_veh_facing; do
  echo "== $t"; timeout 400 tools/venv/Scripts/python.exe -u work/lsw1_levels/build/test/$t.py 2>&1 | grep -a "PASS\|FAIL\|INCONC\|rror" | tail -3 | cut -c1-600
  taskkill //IM PPSSPPWindows64.exe //F >/dev/null 2>&1; sleep 2
done
echo AUDITSDONE
