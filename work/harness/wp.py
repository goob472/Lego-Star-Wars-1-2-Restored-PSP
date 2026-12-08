import websocket, json, struct, time, sys
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=60)
n=[0]
def send(ev, **k):
    n[0]+=1; k.update(event=ev, ticket=str(n[0])); w.send(json.dumps(k)); return str(n[0])
def call(ev, **k):
    t=send(ev,**k)
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")==t: return m
addr=int(sys.argv[1],16)
found=None
while found is None:
    for d in range(0,4):
        a=addr-0x90+d*0xf68
        v=call("memory.read_u32",address=a+0xf20).get("value",0)&0xffffffff
        if v>>16==28: found=a+0x90
addr=found
print("spawned")
print(call("memory.breakpoint.add",address=addr,size=4,write=True,change=True,enabled=True))
hits=0
t0=time.time()
while time.time()-t0<float(sys.argv[2]) and hits<int(sys.argv[3]):
    try: m=json.loads(w.recv())
    except Exception: break
    if m.get("event")=="cpu.stepping":
        pass
        pc=call("cpu.getReg",name="pc"); ra=call("cpu.getReg",name="ra")
        hits+=1; print(hits, round(time.time()-t0,2), "pc",hex(pc.get("uintValue",0)-0x08804000),"ra",hex(ra.get("uintValue",0)-0x08804000), flush=True)
        send("cpu.resume")
