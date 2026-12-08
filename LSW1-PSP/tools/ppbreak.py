"""Boot-time breakpoint helper: ppbreak.py <addr_hex> [max_hits] -> prints regs at each hit (resumes)."""
import sys,json,time,websocket
URL='ws://127.0.0.1:45123/debugger'
ws=websocket.create_connection(URL,timeout=120)
def send(ev,**kw): ws.send(json.dumps(dict(event=ev,**kw)))
addrs=[int(x,16) for x in sys.argv[1].split(',')]; hits=int(sys.argv[2]) if len(sys.argv)>2 else 3
for addr in addrs: send('cpu.breakpoint.add',address=addr,enabled=True)
n=0; t0=time.time()
while n<hits and time.time()-t0<110:
    try: r=json.loads(ws.recv())
    except Exception: break
    if r.get('event')=='cpu.stepping':
        send('cpu.getAllRegs')
        while True:
            q=json.loads(ws.recv())
            if q.get('event')=='cpu.getAllRegs':
                c=q['categories'][0]; R=dict(zip(c['registerNames'],c['uintValues']))
                print('hit',n,{k:hex(R[k]) for k in ('pc','ra','v0','a0','a1','a2','a3','t0','t1','s0','s1','s2','s3')})
                break
        for a in sys.argv[3:]:
            send('memory.read',address=R[a] if a in R else int(a,16),size=64)
            while True:
                q=json.loads(ws.recv())
                if q.get('event')=='memory.read': print('  mem',a,q.get('base64')); break
        n+=1; send('cpu.resume')
for addr in addrs: send('cpu.breakpoint.remove',address=addr)
