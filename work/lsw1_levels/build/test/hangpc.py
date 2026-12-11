"""where does a hung game spin? raw debugger: stop the CPU a few times, print pc/ra and the module address"""
import websocket, json, time, sys, struct
B = 0x08804000
ws = websocket.create_connection('ws://127.0.0.1:45011/debugger', subprotocols=['debugger.ppsspp.org'], timeout=15)
def req(ev, wait=None, **p):
    ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
    while True:
        m = json.loads(ws.recv())
        if m.get('event') in (wait or ev, 'error'): return m
for k in range(int(sys.argv[1]) if len(sys.argv) > 1 else 4):
    print(req('cpu.stepping').get('event'))
    c = req('cpu.getAllRegs'); 
    if 'categories' not in c: print(c); continue
    c = c['categories'][0]; r = dict(zip(c['registerNames'], c['uintValues']))
    print('pc %x ra %x' % (r['pc'] - B, r['ra'] - B), {n: hex(r[n]) for n in ('a0', 'a1', 'a2', 'a3', 's0', 's1', 's2', 's3', 'v0')}, flush=True)
    bt = req('hle.backtrace') if len(sys.argv) > 2 else {}
    for x in bt.get('frames', [])[:12]: print('   ', hex(x['pc'] - B), hex(x.get('entry', 0) - B))
    req('cpu.resume'); time.sleep(0.5)
