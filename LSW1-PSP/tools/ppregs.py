"""ppregs.py [addr_hex ...] : print all GPRs now (e.g. after a crash) and hex-dump 0x80 bytes at each given register name or address."""
import sys, json, base64, struct, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=20)


def call(ev, **kw):
    ws.send(json.dumps(dict(event=ev, **kw)))
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q


q = call('cpu.getAllRegs'); c = q['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
print(' '.join('%s=%x' % (k, v) for k, v in R.items()))
for a in sys.argv[1:]:
    ad = R[a] if a in R else int(a, 16)
    q = call('memory.read', address=ad, size=0x80)
    if 'base64' not in q: print(a, 'unreadable'); continue
    d = base64.b64decode(q['base64']); print('@', a, hex(ad))
    for i in range(0, len(d), 16): print('  %02x:' % i, ' '.join('%08x' % x for x in struct.unpack_from('<4I', d, i)))
