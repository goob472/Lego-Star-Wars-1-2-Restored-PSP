"""ppdump.py <addr_hex> <size_hex> <out> : dump emulated PSP memory to a file via the PPSSPP debugger websocket."""
import sys, json, base64, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=60)
a = int(sys.argv[1], 16); n = int(sys.argv[2], 16); out = bytearray()
while len(out) < n:
    k = min(0x10000, n - len(out))
    ws.send(json.dumps(dict(event='memory.read', address=a + len(out), size=k)))
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in ('memory.read', 'error'): break
    if 'base64' not in q: print('read failed', q); break
    out += base64.b64decode(q['base64'])
open(sys.argv[3], 'wb').write(out); print('dumped', hex(len(out)))
