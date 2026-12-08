"""Test build: LSW2 PSP data with every scene's TST0 regenerated from the LSW2 *PS2* textures
by our converter (own downscale policy). Proves the PS2->PSP texture path in the real engine."""
import sys,os,glob; sys.path.insert(0,os.path.dirname(__file__))
from multiprocessing import Pool
from ttdat import TTDat,write_dat
from nu20 import chunks,replace_chunk
import tst0
W='work'
def conv(name):
    try:
        pb=open(os.path.join(W,'lsw2psp',name),'rb').read()
        gp=os.path.join(W,'lsw2ps2',name[:-4]+'.gsc')
        if not os.path.exists(gp): return name,None,'no ps2'
        gb=open(gp,'rb').read(); gc,_=chunks(gb); pc,_=chunks(pb)
        gt=[x for x in gc if x[0]=='TST0']; pt=[x for x in pc if x[0]=='TST0']
        if not gt or not pt: return name,None,'no tst0'
        _,gp_,gs=gt[0]; _,pp,ps=pt[0]
        G,_=tst0.parse_ps2(gb[gp_:gp_+gs]); P=tst0.parse_psp(pb[pp:pp+ps])
        if len(G)!=len(P): return name,None,'count'
        if any(x['bpp'] is None for x in P): return name,None,'direct-color psp'
        new=tst0.convert_ps2_to_psp(gb[gp_:gp_+gs],pp,budget=int(sys.argv[2]) if len(sys.argv)>2 else 64*64)
        return name,replace_chunk(pb,'TST0',new),'ok'
    except Exception as e: return name,None,'err %r'%e
if __name__=='__main__':
    d=TTDat(os.path.join(W,'lsw2_pspdat.dat'))
    files={d.names[i]:d.raw(i) for i in range(len(d.entries))}
    names=[n for n in files if n.endswith('.psc')]
    from collections import Counter; st=Counter()
    with Pool() as p:
        for n,data,s in p.imap_unordered(conv,names,chunksize=4):
            st[s.split(' ')[0]]+=1
            if data: files[n]=data
            elif s.startswith('err'): print(n,s)
    print(st)
    write_dat(sys.argv[1],files); print('wrote',sys.argv[1])
