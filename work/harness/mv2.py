import websocket, json, struct, sys, time
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5)
def call(ev, **k):
    k.update(event=ev, ticket="1"); w.send(json.dumps(k))
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")=="1": return m
fb=lambda x: struct.unpack("<I",struct.pack("<f",float(x)))[0]
ff=lambda v: struct.unpack("<f",struct.pack("<I",v&0xffffffff))[0]
c=int(sys.argv[1],16); x=float(sys.argv[2]); z=float(sys.argv[3]); offs=[int(a,16) for a in sys.argv[4:]]
for o in offs:
    call("memory.write_u32",address=c+o,value=fb(x)); call("memory.write_u32",address=c+o+8,value=fb(z))
for _ in range(4):
    print([round(ff(call("memory.read_u32",address=c+0x90+4*k)["value"]),3) for k in (0,2)]); time.sleep(0.4)
