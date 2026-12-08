"""Log every hit of a breakpoint (regs + 16 bytes at a register) until the game stops responding.
pptrace.py <addr_hex> <reg> [seconds]  -> prints the last 8 hits"""
import sys,json,time,websocket,base64,struct,collections
ws=websocket.create_connection('ws://127.0.0.1:45123/debugger',timeout=45)
def send(ev,**kw): ws.send(json.dumps(dict(event=ev,**kw)))
def wait(ev):
    while True:
        q=json.loads(ws.recv())
        if q.get('event') in (ev,'error'): return q
addrs=[int(x,16) for x in sys.argv[1].split(',')]; reg=sys.argv[2]; dur=float(sys.argv[3]) if len(sys.argv)>3 else 60
[send('cpu.breakpoint.add',address=a,enabled=True) for a in addrs]
last=collections.deque(maxlen=8); n=0; t0=time.time()
try:
    while time.time()-t0<dur:
        q=wait('cpu.stepping')
        if q.get('event')=='error': continue
        send('cpu.getAllRegs'); c=wait('cpu.getAllRegs')['categories'][0]; R=dict(zip(c['registerNames'],c['uintValues']))
        send('memory.read',address=R[reg],size=16); m=wait('memory.read')
        mem=base64.b64decode(m.get('base64','')) if m.get('base64') else b''
        last.append((n,{k:hex(R[k]) for k in ('pc','ra','a0','a1','a2','a3','s0','s1','s2')},mem.hex()))
        n+=1; send('cpu.resume')
except Exception as e: print('stopped:',type(e).__name__)
print('hits',n)
for x in last: print(x)
