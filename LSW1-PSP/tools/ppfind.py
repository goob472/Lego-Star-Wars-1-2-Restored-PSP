"""ppfind.py <file> <offset> <len> [compare_len]: find the file's bytes [offset, offset+len) in PSP RAM (PPSSPP
debugger) and report every hit plus how the following compare_len bytes differ from the file."""
import sys, json, base64, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=120)
def call(ev, **kw):
    ws.send(json.dumps(dict(event=ev, **kw)))
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q
def mem(a, n): return base64.b64decode(call('memory.read', address=a, size=n)['base64'])
f = open(sys.argv[1], 'rb').read(); off = int(sys.argv[2], 0); n = int(sys.argv[3], 0)
cmp_n = int(sys.argv[4], 0) if len(sys.argv) > 4 else n
pat = f[off:off + n]
hits = []
for base in range(0x8800000, 0xa000000, 0x400000):
    M = mem(base, 0x400000 + 0x1000) if base + 0x401000 <= 0xa000000 else mem(base, 0xa000000 - base)
    i = M.find(pat)
    while i >= 0 and i < 0x400000:
        hits.append(base + i); i = M.find(pat, i + 1)
for h in hits:
    R = mem(h, cmp_n); F = f[off:off + cmp_n]
    diff = [k for k in range(0, cmp_n, 4) if R[k:k+4] != F[k:k+4]]
    print(hex(h), 'diff words', len(diff), [(hex(k), F[k:k+4].hex(), R[k:k+4].hex()) for k in diff[:12]])
print('hits', len(hits))
