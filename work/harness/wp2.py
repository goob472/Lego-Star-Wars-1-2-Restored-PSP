import websocket, json, sys, time
w = websocket.create_connection("ws://127.0.0.1:45001/debugger", timeout=15)
n=[0]
def send(ev, **k):
    n[0]+=1; k.update(event=ev, ticket=str(n[0])); w.send(json.dumps(k)); return str(n[0])
def call(ev, **k):
    t=send(ev,**k)
    while True:
        m=json.loads(w.recv())
        if m.get("ticket")==t: return m
B=0x08804000
addr=int(sys.argv[1],16)
call("memory.breakpoint.add",address=addr,size=4,write=True,change=True,enabled=True)
seen={}
t0=time.time()
while time.time()-t0<float(sys.argv[2]):
    try: m=json.loads(w.recv())
    except Exception: continue
    if m.get("event")=="cpu.stepping":
        pc=call("cpu.getReg",name="pc"); ra=call("cpu.getReg",name="ra")
        k=(hex(pc.get("uintValue",0)-B),hex(ra.get("uintValue",0)-B)); seen[k]=seen.get(k,0)+1
        send("cpu.resume")
print(seen)
