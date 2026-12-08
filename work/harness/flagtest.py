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
c=int(sys.argv[1],16); x,y,z=map(float,sys.argv[2:5])
orig=r(c+0x20c)
offs=[0x90,0x6c,0x9c,0xa8,0x1a0,0x1ac,0x1b8]
def setpos():
    for o in offs:
        for k,v in enumerate((x,y,z)): call("memory.write_u32",address=c+o+4*k,value=fb(v))
for bit in [None]+list(range(0,24)):
    call("memory.write_u32",address=c+0x20c,value=orig)
    if bit is not None:
        if not orig>>bit&1: continue
        call("memory.write_u32",address=c+0x20c,value=orig&~(1<<bit))
    setpos(); time.sleep(1.0)
    p=[round(ff(r(c+0x90+4*k)),3) for k in range(3)]
    print(bit, p)
call("memory.write_u32",address=c+0x20c,value=orig)
