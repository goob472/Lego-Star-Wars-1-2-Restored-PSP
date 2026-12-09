#!/bin/sh
# watch_stage.sh WORKDIR LOG [MAXSECONDS]: return as soon as a new stage_*.done appears, the log shows an error,
# or no Setup.exe is left. Prints the stage list and the log tail.
W="$1"; L="$2"; MAX="${3:-900}"; n0=$(ls "$W"/stage_*.done 2>/dev/null | wc -l); t=0
while [ $t -lt $MAX ]; do
  n=$(ls "$W"/stage_*.done 2>/dev/null | wc -l)
  if grep -a -q "Traceback\|BUILD FAILED\|BUILD OK" "$L" 2>/dev/null; then echo "LOG VERDICT"; break; fi
  if [ "$n" != "$n0" ]; then echo "NEW STAGE"; break; fi
  if ! tasklist 2>/dev/null | grep -qi "Setup.exe"; then echo "NO SETUP PROCESS"; break; fi
  sleep 10; t=$((t+10))
done
[ $t -ge $MAX ] && echo "STILL RUNNING after ${MAX}s (same stage)"
date +%H:%M:%S; ls "$W" | grep stage_ | tr '\n' ' '; echo; tail -5 "$L" 2>/dev/null | cut -c1-240
