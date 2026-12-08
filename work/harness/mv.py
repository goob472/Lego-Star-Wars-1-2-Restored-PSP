"""mv.py CHARID X Y Z : teleport the character with that id (once, no hold), then print pos 3 times over 1.5 s"""
import websocket, json, struct, sys, time
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=5); n=[0]
def call(ev, **k):
    n[0]+=1; t=str(n[0]); k.update(event=ev, ticket=t); w.send(json.dumps(k))
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")==t: return m
B=0x08804000
base=call("memory.read_u32",address=B+0x25c558)["value"]&0xffffffff; cnt=call("memory.read_u32",address=B+0x25de9c)["value"]
fb=lambda x: struct.unpack("<I",struct.pack("<f",float(x)))[0]
ff=lambda v: struct.unpack("<f",struct.pack("<I",v&0xffffffff))[0]
cid=int(sys.argv[1])
for i in range(cnt):
    c=base+i*0xf68
    r=call("memory.read_u32",address=c+0xf20)["value"]&0xffffffff
    if (r>>16)&0xffff==cid:
        if len(sys.argv)>2:
            for off in (0x6c,0x90,0x9c,0xa8):
                for k in range(3): call("memory.write_u32",address=c+off+4*k,value=fb(sys.argv[2+k]))
        for _ in range(4):
            print(hex(c),[round(ff(call("memory.read_u32",address=c+0x90+4*k)["value"]),3) for k in range(3)]); time.sleep(0.4)
