"""Player position helper (LSW2 PSP engine in PPSSPP).
ppplayer.py            -> print the player's position
ppplayer.py x y z      -> teleport the player (writes the current and previous position copies)
The player object is found by its character-table pointer at +0x64 (player create, BOOT 0xfa5d0); position at
+0x6c, with copies at +0x90/+0x9c/+0xa8 (previous frames)."""
import sys, json, base64, struct, websocket
ws = websocket.create_connection('ws://127.0.0.1:45123/debugger', timeout=60)
GP = 0x8a66868
TAB = 0x08804000 + 0x245414


def call(ev, **kw):
    ws.send(json.dumps(dict(event=ev, **kw)))
    while True:
        q = json.loads(ws.recv())
        if q.get('event') in (ev, 'error'): return q


def mem(a, n): return base64.b64decode(call('memory.read', address=a, size=n)['base64'])


def write(a, b): call('memory.write', address=a, base64=base64.b64encode(b).decode())


def player():
    M = mem(0x9c00000, 0x400000)
    for i in range(0, len(M) - 4, 4):
        v = struct.unpack_from('<I', M, i)[0]
        if TAB <= v < TAB + 240 * 0x48 and (v - TAB) % 0x48 == 0:
            o = 0x9c00000 + i - 0x64
            if o >= 0x9c00000:
                x, y, z = struct.unpack('<3f', mem(o + 0x6c, 12))
                if all(abs(q) < 1000 for q in (x, y, z)) and (x, y, z) != (0, 0, 0): return o
    return None


if __name__ == '__main__':
    o = player()
    if o is None: sys.exit('player not found')
    if len(sys.argv) == 4:
        p = struct.pack('<3f', *map(float, sys.argv[1:4]))
        for off in (0x6c, 0x90, 0x9c, 0xa8): write(o + off, p)
    print(hex(o), [round(q, 3) for q in struct.unpack('<3f', mem(o + 0x6c, 12))])
