"""place.py CHAR_PTR_HEX X Y Z : one-shot move of an AI character, writing every position copy in its struct
(keeps each copy's offset from the main position at +0x90). Prints the position over the next 3 s."""
import websocket, json, base64, struct, sys, time
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=10); n = [0]
def call(ev, **k):
    n[0] += 1; t = str(n[0]); k.update(event=ev, ticket=t); w.send(json.dumps(k))
    while True:
        m = json.loads(w.recv())
        if m.get("ticket") == t: return m
fb = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]
c = int(sys.argv[1], 16); tx, ty, tz = map(float, sys.argv[2:5])
d = base64.b64decode(call("memory.read", address=c, size=0xf68)["base64"])
px, py, pz = struct.unpack_from("<3f", d, 0x90)
offs = [o for o in range(0, 0xf68 - 12, 4) if abs(struct.unpack_from("<f", d, o)[0] - px) < 0.05 and abs(struct.unpack_from("<f", d, o + 8)[0] - pz) < 0.05]
for o in offs:
    x, y, z = struct.unpack_from("<3f", d, o)
    call("memory.write_u32", address=c + o, value=fb(tx + x - px))
    call("memory.write_u32", address=c + o + 4, value=fb(ty + y - py))
    call("memory.write_u32", address=c + o + 8, value=fb(tz + z - pz))
for _ in range(6):
    time.sleep(0.5)
    print([round(v, 3) for v in struct.unpack("<3f", base64.b64decode(call("memory.read", address=c + 0x90, size=12)["base64"]))])
