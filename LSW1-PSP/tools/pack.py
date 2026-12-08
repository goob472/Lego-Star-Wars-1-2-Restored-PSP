"""pack.py <out.dat> name=path [name=path ...] [@listfile] : LSW2 PSP archive with files replaced/added
(name '-' path deletes; @listfile = one name=path per line)."""
import sys,os; sys.path.insert(0,os.path.dirname(__file__))
from ttdat import TTDat,write_dat
d=TTDat('work/lsw2_pspdat.dat'); f={d.names[i]:d.raw(i) for i in range(len(d.entries))}
args=[]
for a in sys.argv[2:]:
    if a.startswith('@'): args+=[l.strip() for l in open(a[1:]) if l.strip()]
    else: args.append(a)
for a in args:
    k,_,v=a.partition('=')
    if v=='-': f.pop(k.lower(),None)
    else: f[k.lower()]=open(v,'rb').read()
write_dat(sys.argv[1],f); print('packed',len(args),'changes')
