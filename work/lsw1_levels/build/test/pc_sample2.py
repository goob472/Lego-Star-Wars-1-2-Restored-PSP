import os, sys, time, json
sys.argv=[sys.argv[0],'info']; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lt
f=lt.attach(); f.pausing=True; out=[]
B=0x08804000
def stopped():
    return f.call('cpu.status').get('stepping')
for k in range(3):
    if not stopped():
        f.ws.send(json.dumps({'event':'cpu.stepping'}))
        t=time.time()
        while time.time()-t<5 and not stopped(): time.sleep(0.05)
    st=f.call('cpu.status'); b={'pc':'%#x'%(st['pc']-B)}
    regs=f.call('cpu.getAllRegs'); gr=regs['categories'][0]
    b['ra']='%#x'%(gr['uintValues'][31]-B); b['sp']='%#x'%gr['uintValues'][29]
    for th in f.call('hle.thread.list')['threads']:
        b['thr_%s_%d'%(th['name'],th['id'])]='pc=%#x st=%s'%(th['pc']-B, th.get('status'))
        if th['name'] in ('user_main','NuSoundPSP_LoadThread','bgProc_ThreadID','__StreamThread','MemStickThreadId'):
            try: b['bt_%s_%d'%(th['name'],th['id'])]=[('pc=%#x'%(fr['pc']-B),'entry=%#x'%(fr.get('entry',B)-B),'sp=%#x'%fr.get('sp',0)) for fr in f.call('hle.backtrace',thread=th['id'])['frames'][:8]]
            except Exception as e: b['bt_%s'%th['name']]=str(e)
    out.append(b)
    f.ws.send(json.dumps({'event':'cpu.resume'})); time.sleep(0.7)
    # drain
    f.ws.settimeout(0.3)
    try:
        while True: f.ws.recv()
    except Exception: pass
    f.ws.settimeout(10)
open(os.path.join(lt.HERE,'hang1','stops.json'),'w').write(json.dumps(out,indent=1))
print(json.dumps(out,indent=1)[:6000])
print('final', f.call('cpu.status'))
