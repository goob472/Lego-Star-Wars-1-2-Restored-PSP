"""Debugger helpers for BH testing (player 1 client). Usage: bhdbg.py state|chars|catch"""
import websocket, json, struct, sys
B = 0x08804000
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5)
n = 0
def call(ev, **k):
    global n; n += 1; t = str(n); k.update(event=ev, ticket=t); w.send(json.dumps(k))
    while True:
        m = json.loads(w.recv())
        if m.get("ticket") == t:
            if m.get("event") == "error": raise RuntimeError(m)
            return m
def r32(a): return call("memory.read_u32", address=a)["value"] & 0xffffffff
def w32(a, v): call("memory.write_u32", address=a, value=v & 0xffffffff)
def f(a): return struct.unpack("<f", struct.pack("<I", r32(a)))[0]
def fb(x): return struct.unpack("<I", struct.pack("<f", x))[0]
cmd = sys.argv[1]
print("flag", r32(B + 0x25c324))
base = r32(B + 0x25c558); cnt = r32(B + 0x25de9c); p1 = r32(B + 0x25c0fc)
print("chars base %x count %d p1 %x" % (base, cnt, p1))
if cmd in ("chars", "catch"):
    tgt = None
    for i in range(cnt):
        c = base + i * 0xf68
        fl = r32(c + 0x20c); pos = [f(c + 0x90 + 4 * k) for k in range(3)]
        b29b = r32(c + 0x298) >> 24 & 0xff; b290 = r32(c + 0x290) & 0xff
        is_t = (fl & 0x1001) == 0x1001 and b29b == 0 and b290 == 0xff
        print("%2d %x flags %08x pos %s %s" % (i, c, fl, ["%.2f" % v for v in pos], "TARGET?" if is_t else ""))
        if is_t and tgt is None: tgt = (c, pos)
    if cmd == "catch" and tgt and p1:
        c, pos = tgt
        for k, v in enumerate((pos[0] + 0.3, pos[1], pos[2])):
            w32(p1 + 0x90 + 4 * k, fb(v))
        print("moved P1 next to target", hex(c))
