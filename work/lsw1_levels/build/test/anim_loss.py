import os, sys, glob, struct
R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')).replace(os.sep, '/'); sys.path.insert(0,R+'/LSW1-PSP/tools')
import gen_disp as G
tot=0
for p in sorted(glob.glob(R+'/LSW1-PSP/work/lsw1/levels/**/*.gsc',recursive=True)):
    try:
        gb=open(p,'rb').read(); c={t:(a,s) for t,a,s in G.chunks(gb)[0]}
        if 'ALIB' not in c or 'IABL' not in c: continue
        ip=c['INST'][0]; ni=struct.unpack_from('<I',gb,ip+8)[0]
        an=[i for i in range(ni) if struct.unpack_from('<I',gb,ip+16+i*80+72)[0]]
        names=G.force_names(p)|G.obstacle_names(p); b,keep=G.anim_plan(gb,names)
        np_=c['NTBL'][0]; sp=c['SPEC'][0]; ns=struct.unpack_from('<I',gb,sp+8)[0]; sn={}
        for i in range(ns):
            inst,no=struct.unpack_from('<II',gb,sp+16+i*80+64); sn[inst]=gb[np_+0xc+no:gb.index(b'\0',np_+0xc+no)].decode('latin1')
        lost=[sn[i] for i in an if i in sn and i not in b]; nospec=[i for i in an if i not in sn]
        if lost or nospec: print('%-22s ALIB %4dK anim %3d bound %3d  dropped specials %3d %s  animated without special %d'%(os.path.basename(p),c['ALIB'][1]>>10,len(an),len(b),len(lost),lost[:400] if '-v' in sys.argv else lost[:6],len(nospec)))
        tot+=len(lost)
    except Exception as e: print(os.path.basename(p),'ERR',repr(e)[:80])
print('total dropped',tot)
