"""Close only the emulators the test tools started: own(pid) records pid + start time, killmine() ends exactly those. Never by program name."""
import os, sys
LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_own_pids.txt')


def started(pid):
    import win32api, win32con, win32process
    try: h = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    except Exception: return None
    try:
        if win32process.GetExitCodeProcess(h) != 259: return None
        return win32process.GetProcessTimes(h)['CreationTime'].strftime('%Y%m%d%H%M%S%f')
    finally: win32api.CloseHandle(h)


_hook = []


def own(pid):
    """remember it; whatever happens to the test, the emulator goes with it (set KEEP_EMU to leave it open)"""
    t = started(pid)
    if t: open(LIST, 'a').write('%d %s\n' % (pid, t))
    if not _hook and not os.environ.get('KEEP_EMU'): import atexit; _hook.append(atexit.register(killmine))


def killmine():
    import subprocess
    n = 0
    try: lines = open(LIST).read().split('\n')
    except OSError: return 0
    for l in lines:
        w = l.split()
        if len(w) == 2 and started(int(w[0])) == w[1]: subprocess.run(['taskkill', '/PID', w[0], '/F'], capture_output=True); n += 1
    try: os.remove(LIST)
    except OSError: pass
    return n


if __name__ == '__main__': print('closed', killmine())
