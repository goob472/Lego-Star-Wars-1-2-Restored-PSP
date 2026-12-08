import sys,struct
sys.path.insert(0,'/tmp/bp/tools')
from nu20 import chunks
def specs(gb):
    c={t:(p,s) for t,p,s in chunks(gb)[0]}
    np_=c['NTBL'][0]; sp=c['SPEC'][0]; ns=struct.unpack_from('<I',gb,sp+8)[0]
    ip=c['INST'][0]
    out=[]
    for i in range(ns):
        r=sp+16+i*80
        m=struct.unpack_from('<16f',gb,r); inst,no=struct.unpack_from('<II',gb,r+64)
        nm=gb[np_+0xc+no:gb.index(b'\x00',np_+0xc+no)].decode()
        ir=ip+16+inst*80
        im=struct.unpack_from('<16f',gb,ir); obj=struct.unpack_from('<I',gb,ir+64)[0]&0xffff
        out.append(dict(i=i,name=nm,inst=inst,obj=obj,m=m,im=im))
    return out,c
if __name__=='__main__':
    gb=open(sys.argv[1],'rb').read(); s,c=specs(gb)
    print([ (t,sz) for t,(p,sz) in c.items()])
    for x in s:
        if any(k in x['name'].lower() for k in sys.argv[2:]): print(x['i'],x['name'],x['inst'],x['obj'],[round(v,2) for v in x['m'][12:15]],[round(v,2) for v in x['im'][12:15]])
