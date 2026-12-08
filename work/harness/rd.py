"""rd.py GHIDRA_ADDR... : read u32s from the running player-1 client (module base 0x08804000)."""
import websocket, json, sys
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5)
for i, a in enumerate(sys.argv[1:]):
    w.send(json.dumps({"event": "memory.read_u32", "ticket": str(i), "address": 0x08804000 + int(a, 16)}))
    while True:
        m = json.loads(w.recv())
        if m.get("ticket") == str(i): print(a, m.get("value"), hex(m.get("value", 0) & 0xffffffff)); break
