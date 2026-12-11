import os, sys, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
f = C.start(); B = 0x08804000; f.ws.settimeout(10)
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(*ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') in ev or m.get('event') == 'error': return m
P = [0xf6638, 0xf6640, 0xf6648, 0xf6650, 0xf6654, 0xf665c, 0xf6668, 0xf6670, 0xf6678, 0xf6680, 0xf6758, 0xf6768, 0xf67ac, 0xf67bc]
tx('cpu.stepping'); print(rx('cpu.stepping'))
for a in P: tx('cpu.breakpoint.add', address=B + a, enabled=True); r = rx('cpu.breakpoint.add'); 
tx('cpu.breakpoint.list'); m = rx('cpu.breakpoint.list'); print(len(m['breakpoints']), [(hex(b['address'] - B), b['enabled']) for b in m['breakpoints']])
tx('cpu.resume'); n = 0; t0 = time.time()
while n < 24:
    m = json.loads(f.ws.recv())
    if m['event'] in ('cpu.resume', 'cpu.stepping', 'error'): print(round(time.time() - t0, 3), {k: (hex(v - B) if k == 'pc' else v) for k, v in m.items()})
    if m['event'] == 'cpu.stepping': n += 1; tx('cpu.resume')
__import__('killmine').killmine()
