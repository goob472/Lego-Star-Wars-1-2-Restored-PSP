import websocket, json, struct, sys, time
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5)
def call(ev, **k):
    k.update(event=ev, ticket="1"); w.send(json.dumps(k))
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")=="1": return m
fb=lambda x: struct.unpack("<I",struct.pack("<f",float(x)))[0]
ff=lambda v: struct.unpack("<f",struct.pack("<I",v&0xffffffff))[0]
r=lambda a: call("memory.read_u32",address=a)["value"]&0xffffffff
c=0xa0cbf38
for x,y,z in [(24.60,0.30,-20.55),(24.55,0.30,-20.60),(24.66,0.30,-20.62),(24.62,0.25,-20.50),(24.70,0.25,-20.70),(24.80,0.30,-20.62)]:
    for o in (0x90,0x6c,0x9c,0xa8,0xf8,0x1a0,0x1ac,0x1b8,0x390,0x3a0,0x3e8,0xf54):
        for k,v in enumerate((x,y,z)): call("memory.write_u32",address=c+o+4*k,value=fb(v))
    time.sleep(0.8)
    print((x,y,z),'->',[round(ff(r(c+0x90+4*k)),3) for k in range(3)])
