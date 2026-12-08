"""Hub test with TST0 (aligned textures), MS00 and DISP meshes all converted from the PS2 twin."""
import sys,os,struct; sys.path.insert(0,os.path.dirname(__file__))
from nu20 import chunks,replace_chunk
import tst0,ms00,build_geomtest
G='work/lsw2ps2/levels/map/map/map.gsc'; Pp='work/lsw2psp/levels/map/map/map.psc'
build_geomtest.main(G,Pp,'build/_hub_geom.psc')
pb=open('build/_hub_geom.psc','rb').read(); gb=open(G,'rb').read()
gc={t:(p,s) for t,p,s in chunks(gb)[0]}
def cur(tag):
    c={t:(p,s) for t,p,s in chunks(pb)[0]}; return c[tag]
# materials
p,s=cur('MS00'); gp,gs=gc['MS00']
if struct.unpack_from('<I',gb,gp+8)[0]==struct.unpack_from('<I',pb,p+8)[0]:
    new=ms00.convert(gb[gp:gp+gs],p); pb=replace_chunk(pb,'MS00',new); print('MS00 converted, size',len(new),'orig',s)
# textures (first 116 align on the hub)
p,s=cur('TST0'); gp,gs=gc['TST0']
Gt,_=tst0.parse_ps2(gb[gp:gp+gs]); Pt=tst0.parse_psp(pb[p:p+s]); out=[]
for i,t in enumerate(Pt):
    d=tst0.decode_ps2(Gt[i]) if i<116 else None
    out.append(tst0.downscale(d,max(1,d['w']//t['w'])) if d and t['bpp'] else t)
pb=replace_chunk(pb,'TST0',tst0.encode_psp(out,p)); print('TST0 converted')
open('build/map_full.psc','wb').write(pb); print('size',len(pb))
