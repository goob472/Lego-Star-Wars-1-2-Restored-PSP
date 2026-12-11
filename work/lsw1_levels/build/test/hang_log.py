import os, sys, time, json
sys.argv=[sys.argv[0],'info']; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lt
f=lt.attach(); B=0x08804000; lines=[]
f.ws.settimeout(0.5); t=time.time()
while time.time()-t<6:
    try:
        m=json.loads(f.ws.recv())
        if m.get('event')=='log': lines.append('%s %s %s'%(m.get('header',''),m.get('channel',''),m.get('message','').rstrip()))
    except Exception: pass
f.ws.settimeout(10)
open(os.path.join(lt.HERE,'hang1','ppsspp_log_live6s.txt'),'w').write('\n'.join(lines))
print(len(lines),'log lines'); print('\n'.join(lines[-30:]))
d=f.call('memory.disasm', address=B+0x6b37c, count=90)
txt='\n'.join('%#x %s %s'%(l['address']-B,l['name'],l['params']) for l in d['lines'])
open(os.path.join(lt.HERE,'hang1','disasm_6b37c.txt'),'w').write(txt)
print(txt[:3500])
