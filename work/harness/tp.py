"""Teleport player 1: tp.py X Y Z  (holds the position for ~2 s)."""
import websocket, json, struct, sys, time
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5); n = [0]
def call(ev, **k):
    n[0] += 1; t = str(n[0]); k.update(event=ev, ticket=t); w.send(json.dumps(k))
    while True:
        m = json.loads(w.recv())
        if m.get("ticket") == t: return m
B = 0x08804000
p1 = call("memory.read_u32", address=B + 0x25c0fc)["value"] & 0xffffffff
if p1 < 0x08800000: sys.exit("player 1 not spawned yet (p1=%x); try again" % p1)
fb = lambda x: struct.unpack("<I", struct.pack("<f", float(x)))[0]
for _ in range(20):
    for base_off in (0x6c, 0x90, 0x9c, 0xa8):  # position + its previous/physics copies
        for k in range(3): call("memory.write_u32", address=p1 + base_off + 4 * k, value=fb(sys.argv[1 + k]))
    time.sleep(0.1)
print("p1", hex(p1), "->", sys.argv[1:4])
