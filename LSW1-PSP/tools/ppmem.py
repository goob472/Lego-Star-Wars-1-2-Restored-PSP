"""ppmem.py <addr_hex> <size_hex> [hits] [w]  (w: write breakpoint) : memory READ breakpoint; on each hit print pc/ra and a few regs, resume.
Stops after <hits> hits (default 5) or 60 s without a hit."""
import sys, json, time, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=60)


def send(ev, **kw): ws.send(json.dumps(dict(event=ev, **kw)))


def wait(ev):
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q


a = int(sys.argv[1], 16); n = int(sys.argv[2], 16); hits = int(sys.argv[3]) if len(sys.argv) > 3 else 5
send('memory.breakpoint.add', address=a, size=n, enabled=True, log=False, read=(len(sys.argv)<5), write=(len(sys.argv)>4), change=False)
print(wait('memory.breakpoint.add'))
import os
SKIP = set(os.environ.get('PPSKIP', '').split(','))
got = 0; t0 = time.time()
while got < hits and time.time() - t0 < 60:
    try: r = json.loads(ws.recv())
    except Exception: break
    if r.get('event') != 'cpu.stepping': continue
    send('cpu.getAllRegs'); q = wait('cpu.getAllRegs')
    c = q['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
    if '%x' % R.get('pc', 0) in SKIP: send('cpu.resume'); continue
    print('hit pc=%x ra=%x a0=%x a1=%x s0=%x s1=%x v0=%x' % (R.get('pc', 0), R['ra'], R['a0'], R['a1'], R['s0'], R['s1'], R['v0']))
    got += 1; t0 = time.time()
    send('cpu.resume')
send('memory.breakpoint.remove', address=a, size=n); send('cpu.resume')
print('hits', got)
