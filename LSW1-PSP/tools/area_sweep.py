"""area_sweep.py [index ...] : warp through LSW1 areas in one running PPSSPP session (game must be in-level or in
the hub) and flag hangs. Per area: warp, wait, skip crawl/cutscene with START, wait, then sample the user_main
thread's PC; a thread that stays 'running' inside one small code range for every sample is reported as a hang.
Screenshots: build/shots/sweep_<index>.png.  No index = every LSW1 area from build/lsw1_area_index.json except
_Status screens."""
import sys, os, json, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppdbg
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
BASE = 0x8804000


def user_main(ws):
    for t in ppdbg.call(ws, 'hle.thread.list').get('threads', []):
        if t['name'] == 'user_main': return t['pc'] - BASE, t.get('status')


def sample(ws, n=6, gap=0.3):
    out = []
    for _ in range(n):
        out.append(user_main(ws)); time.sleep(gap)
    return out


def area(ws, i, name):
    subprocess.run([sys.executable, '-I', 'tools/warp.py', str(i)], stdout=subprocess.DEVNULL)
    hang = False; pcs = set()
    # sample after the load, after START (skips a crawl / cutscene, or pauses a level), after another START
    for step in range(3):
        time.sleep(22 if step == 0 else 14)
        s = sample(ws)
        running = [pc for pc, st in s if st == 1]
        if len(running) == len(s) and max(running) - min(running) < 0x400: hang = True
        pcs |= {hex(pc) for pc, _ in s}
        if hang: break
        if step == 0:
            subprocess.run(['powershell', '-File', 'tools/winshot.ps1', '-Out', 'build/shots/sweep_%d.png' % i],
                           stdout=subprocess.DEVNULL)
        if step < 2: ppdbg.press(ws, 'start')
    print('%3d %-24s %s  pcs %s' % (i, name, 'HANG' if hang else 'ok  ', sorted(pcs)[:5]), flush=True)
    return hang


if __name__ == '__main__':
    idx = json.load(open('build/lsw1_area_index.json'))
    names = {i: n for i, n, c in idx if i is not None}
    todo = [int(a) for a in sys.argv[1:]] or [i for i, n, c in idx if i is not None and not n.endswith('_Status')]
    ws = ppdbg.conn()
    hangs = []
    for i in todo:
        if area(ws, i, names.get(i, '?')):
            hangs.append(i); break   # a hung game cannot warp further; restart PPSSPP and resume after it
    print('hangs:', hangs)
