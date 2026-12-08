"""Memory write watch: ppwatch.py <addr_hex> <size> [max_hits] [seconds] [--change] -> prints pc/ra and the new value
at each write (PPSSPP memory breakpoint, resumes after each hit; --change = only writes that change the value).
Run it in the background, then trigger the write."""
import sys, json, time, struct, base64, websocket
change = '--change' in sys.argv; sys.argv = [a for a in sys.argv if a != '--change']
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=5)
def send(ev, **kw): ws.send(json.dumps(dict(event=ev, **kw)))
def wait(ev):
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q
addr = int(sys.argv[1], 16); size = int(sys.argv[2], 0)
hits = int(sys.argv[3]) if len(sys.argv) > 3 else 10; secs = float(sys.argv[4]) if len(sys.argv) > 4 else 60
send('memory.breakpoint.add', address=addr, size=size, read=False, write=True, change=change, enabled=True, log=False)
print(wait('memory.breakpoint.add'), flush=True)
n = 0; t0 = time.time()
while n < hits and time.time() - t0 < secs:
    try: r = json.loads(ws.recv())
    except Exception: continue
    if r.get('event') != 'cpu.stepping': continue
    send('cpu.getAllRegs'); q = wait('cpu.getAllRegs')
    c = q['categories'][0]; R = dict(zip(c['registerNames'], c['uintValues']))
    send('memory.read', address=addr, size=size); m = base64.b64decode(wait('memory.read')['base64'])
    print('hit', n, 'pc', hex(R['pc']), 'vaddr', hex(R['pc'] - 0x08804000), 'ra', hex(R['ra']),
          'ra_v', hex(R['ra'] - 0x08804000), 'a0', hex(R['a0']), 'val', [round(v, 2) for v in struct.unpack('<%df' % (size // 4), m)], flush=True)
    n += 1; send('cpu.resume')
send('memory.breakpoint.remove', address=addr, size=size)
