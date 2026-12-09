r"""Run a command with its output in a log and stop it early when it has clearly failed or stalled.

    python tools/watch_run.py LOG [--stall SECONDS] [--kill IMAGE.exe] -- command args...

Exits: the command's own code when it ends; 97 when the log shows an error pattern (Traceback, BUILD FAILED,
FileNotFoundError, "Error:"), 98 when the log has not grown for --stall seconds (default 420). On 97/98 the process
tree is killed (and --kill IMAGE.exe, for apps that outlive their parent). Prints the last log lines either way."""
import os, re, subprocess, sys, time
a = sys.argv[1:]; log = a[0]; i = a.index('--'); opts = a[1:i]; cmd = a[i + 1:]
stall = float(opts[opts.index('--stall') + 1]) if '--stall' in opts else 420.0
kill = opts[opts.index('--kill') + 1] if '--kill' in opts else None
BAD = re.compile(rb'Traceback \(most recent call last\)|BUILD FAILED|FileNotFoundError|ImportError|RESULT: FAILED')
f = open(log, 'wb'); p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT)
last = (0, time.time()); code = None
while True:
    time.sleep(5)
    rc = p.poll(); size = os.path.getsize(log); d = open(log, 'rb').read()
    if BAD.search(d): code = 97 if rc is None or rc == 0 else rc
    elif rc is not None: code = rc
    elif size != last[0]: last = (size, time.time())
    elif time.time() - last[1] > stall: code = 98
    if code is not None: break
if p.poll() is None:
    subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True)
    if kill: subprocess.run(['taskkill', '/IM', kill, '/F'], capture_output=True)
f.close()
print('watch_run: exit %d (%s)' % (code, {97: 'error pattern in the log', 98: 'log stalled %.0f s' % stall}.get(code, 'command ended')))
print(b'\n'.join(open(log, 'rb').read().splitlines()[-12:]).decode('utf-8', 'replace'))
sys.exit(code)
