import os, sys, time, collections, json
sys.argv=[sys.argv[0],'info']; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lt
f=lt.attach(); c=collections.Counter(); out={}
for i in range(60):
    for th in f.call('hle.thread.list')['threads']:
        if th['name']=='user_main': c[th['pc']-0x08804000]+=1
    time.sleep(0.05)
out['user_main_pc_ghidra']=[('%#x'%a,n) for a,n in c.most_common(20)]
f.pausing=True
bts=[]
for k in range(3):
    f.call('cpu.stepping'); time.sleep(0.1)
    st=f.call('cpu.status'); regs=f.call('cpu.getAllRegs')
    b={'pc':'%#x'%(st['pc']-0x08804000)}
    for th in f.call('hle.thread.list')['threads']:
        if th['name'] in ('user_main','NuSoundPSP_LoadThread','bgProc_ThreadID','__StreamThread'):
            try: b['bt_%s_%d'%(th['name'],th['id'])]=[('%#x'%(fr['pc']-0x08804000),'%#x'%(fr.get('entry',0)-0x08804000)) for fr in f.call('hle.backtrace',thread=th['id'])['frames'][:8]]
            except Exception as e: b['bt_%s'%th['name']]=str(e)
    try:
        gr=regs['categories'][0]; b['ra']='%#x'%(gr['uintValues'][31]-0x08804000)
    except Exception as e: b['ra']=str(e)
    bts.append(b); f.call('cpu.resume'); time.sleep(0.4)
f.pausing=False
out['stops']=bts
open(os.path.join(lt.HERE,'hang1','pc_samples.json'),'w').write(json.dumps(out,indent=1))
print(json.dumps(out,indent=1)[:4000])
