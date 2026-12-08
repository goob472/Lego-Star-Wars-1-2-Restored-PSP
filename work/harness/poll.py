import websocket, json, struct, time, sys
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5)
def call(ev, **k):
    k.update(event=ev, ticket="1"); w.send(json.dumps(k))
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")=="1": return m
r=lambda a: call("memory.read_u32",address=a)["value"]&0xffffffff
ff=lambda v: struct.unpack("<f",struct.pack("<I",v))[0]
c=0xa0cafd0; last=None; t0=time.time()
while time.time()-t0<float(sys.argv[1]):
    try: v=(r(c+0xf22)&0xffff, round(ff(r(c+0x90)),3),round(ff(r(c+0x94)),3),round(ff(r(c+0x98)),3), hex(r(c+0x20c)))
    except Exception as e: continue
    if v!=last: print(round(time.time()-t0,2),v); last=v
