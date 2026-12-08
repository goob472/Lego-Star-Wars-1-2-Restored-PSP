"""Hub test: first 116 textures of levels/map/map/map.psc replaced by PS2-decoded versions at our own sizes."""
import sys,os; sys.path.insert(0,os.path.dirname(__file__))
from nu20 import chunks,replace_chunk; import tst0
from ttdat import TTDat,write_dat
from collections import Counter
gb=open('work/lsw2ps2/levels/map/map/map.gsc','rb').read(); pb=open('work/lsw2psp/levels/map/map/map.psc','rb').read()
gc,_=chunks(gb); pc,_=chunks(pb)
_,a,s=[x for x in gc if x[0]=='TST0'][0]; G,_=tst0.parse_ps2(gb[a:a+s])
_,b,t=[x for x in pc if x[0]=='TST0'][0]; P=tst0.parse_psp(pb[b:b+t])
out=[]; sizes=Counter()
for i,p in enumerate(P):
    d=tst0.decode_ps2(G[i]) if i<116 else None
    if d:
        n=tst0.downscale(d,tst0.pick_factor(d['w'],d['h'],int(sys.argv[1]) if len(sys.argv)>1 else 32*32)); out.append(n)
        sizes['ours' if (n['w'],n['h'])!=(p['w'],p['h']) else 'same']+=1
    else: out.append(p); sizes['kept']+=1
print(sizes)
pb2=replace_chunk(pb,'TST0',tst0.encode_psp(out,b))
d=TTDat('work/lsw2_pspdat.dat')
files={d.names[i]:d.raw(i) for i in range(len(d.entries))}; files['levels/map/map/map.psc']=pb2
write_dat('build/textest/PSP_GAME/USRDIR/pspdat.dat',files); print('ok')
