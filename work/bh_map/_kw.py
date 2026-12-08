import os,re,collections
kws=[b'bounty',b'carbon',b'captur',b'target',b'hunter',b'mission',b'bountyhelmet',b'bobafett',b'ig88',b'4lom',b'bossk',b'dengar',b'greedo',b'zuckuss',b'jango']
def walk(r):
    d={}
    for dp,_,fs in os.walk(r):
        for f in fs:
            p=os.path.join(dp,f); k=os.path.relpath(p,r).replace(chr(92),'/')
            if k.startswith('stuff/text'): continue
            s=os.path.splitext(k)[0]
            ext=os.path.splitext(k)[1]
            if ext in('.gsc','.psc'): k=s+'.<sc>'
            data=open(p,'rb').read().lower()
            c={kw.decode():len(re.findall(re.escape(kw),data)) for kw in kws}
            c={a:b for a,b in c.items() if b}
            if c: d[k]=c
    return d
A=walk('ps2_extract');B=walk('psp_extract')
for kw in ['bounty','carbon','captur','target','hunter','mission','bountyhelmet','zuckuss']:
    print('=====',kw)
    for k in sorted(set(A)|set(B)):
        a=A.get(k,{}).get(kw,0);b=B.get(k,{}).get(kw,0)
        if a or b:
            if kw in('bounty','carbon','captur','bountyhelmet','zuckuss','mission') or a!=b: print(f'  {k}  ps2={a} psp={b}' + ('  <-- DIFF' if a!=b else ''))
