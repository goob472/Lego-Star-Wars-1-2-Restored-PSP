"""ppchain.py <bp_hex> <reg> [off,off,...] : at the breakpoint, follow reg -> [+off] pointer chain and hex-dump each hop (0x80 bytes)."""
import sys, json, time, base64, struct, websocket
URL = 'ws://127.0.0.1:45123/debugger'
ws = websocket.create_connection(URL, timeout=120)


def send(ev, **kw): ws.send(json.dumps(dict(event=ev, **kw)))


def wait(ev):
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q


def mem(a, n=0x80):
    send('memory.read', address=a, size=n)
    q = wait('memory.read')
    return base64.b64decode(q['base64']) if 'base64' in q else None


bp = int(sys.argv[1], 16); reg = sys.argv[2]
offs = [int(x, 16) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else []
send('cpu.breakpoint.add', address=bp, enabled=True)
t0 = time.time()
while time.time() - t0 < 110:
    r = json.loads(ws.recv())
    if r.get('event') == 'cpu.stepping': break
send('cpu.getAllRegs'); q = wait('cpu.getAllRegs')
c = q['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
print({k: hex(R[k]) for k in ('pc', 'ra', 'v0', 'a0', 'a1', 'a2', 't0', 't1', 's3', 's4')})
a = R[reg]
for k in [None] + offs:
    if k is not None:
        d = mem(a + k, 4)
        if d is None: print('bad read', hex(a + k)); break
        a = struct.unpack('<I', d)[0]
    d = mem(a)
    print('@', hex(a), '+%s' % (hex(k) if k is not None else ''))
    if d is None: print('  unreadable'); break
    for i in range(0, len(d), 16): print('  %02x:' % i, ' '.join('%08x' % x for x in struct.unpack_from('<4I', d, i)))
send('cpu.breakpoint.remove', address=bp)
