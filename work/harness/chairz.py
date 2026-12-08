"""chairz.py Z : set chair B's collision-origin z (all RAM copies found for the hub load)."""
import websocket, json, struct, sys
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=10); n = [0]
def call(ev, **k):
    n[0] += 1; t = str(n[0]); k.update(event=ev, ticket=t); w.send(json.dumps(k))
    while True:
        m = json.loads(w.recv())
        if m.get("ticket") == t: return m
fb = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]
for a in (0x98c2fe0, 0x98c3020, 0x9c91630, 0xa032d98, 0xa0393d4):
    call("memory.write_u32", address=a + 8, value=fb(float(sys.argv[1])))
