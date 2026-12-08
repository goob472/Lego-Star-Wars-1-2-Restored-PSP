import websocket, json, struct, sys, base64
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=10)
def call(ev, **k):
    k.update(event=ev, ticket="1"); w.send(json.dumps(k))
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")=="1": return m
c=int(sys.argv[1],16); tx=float(sys.argv[2]); tz=float(sys.argv[3])
m=call("memory.read",address=c,size=0xf68)
d=base64.b64decode(m["base64"])
for o in range(0,len(d)-3,4):
    v=struct.unpack_from("<f",d,o)[0]
    if abs(v-tx)<0.02 or abs(v-tz)<0.02: print(hex(o),round(v,4))
