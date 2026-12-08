"""ppcond.py <bp_hex> <condition> [dumpreg] [n] : conditional breakpoint; on hit print regs and hex-dump n bytes at dumpreg."""
import sys, json, time, base64, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=200)


def send(ev, **kw): ws.send(json.dumps(dict(event=ev, **kw)))


def wait(ev):
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q


bp = int(sys.argv[1], 16)
send('cpu.breakpoint.add', address=bp, enabled=True, condition=sys.argv[2]); print(wait('cpu.breakpoint.add'))
t0 = time.time()
while time.time() - t0 < 190:
    r = json.loads(ws.recv())
    if r.get('event') == 'cpu.stepping': break
else:
    print('no hit'); sys.exit()
send('cpu.getAllRegs'); q = wait('cpu.getAllRegs')
c = q['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
print(' '.join('%s=%x' % (k, v) for k, v in R.items()))
if len(sys.argv) > 3:
    a = R[sys.argv[3]]; n = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x80
    send('memory.read', address=a - 0x40, size=n); d = base64.b64decode(wait('memory.read').get('base64', ''))
    for i in range(0, len(d), 16): print('%08x  %s' % (a - 0x40 + i, d[i:i + 16].hex(' ')))
send('cpu.breakpoint.remove', address=bp); send('cpu.resume')
