"""Extract named specials from a PS2 LSW2 .gsc into a simple mesh dict (world space) + textures."""
import sys,struct,re
sys.path.insert(0,'/tmp/bp/tools'); sys.path.insert(0,'/tmp/bp/scripts')
import numpy as np
from nu20 import chunks
import geom,emit,tst0
from specs import specs
_cache={}
def load(path):
    if path in _cache: return _cache[path]
    gb=open(path,'rb').read(); sp,c=specs(gb)
    op,osz=c['OBJ0']; objs=geom.ps2_objects(gb[op:op+osz],op)
    mp,_=c['MS00']; nmat=struct.unpack_from('<I',gb,mp+8)[0]
    mats=[]
    for i in range(nmat):
        g=gb[mp+16+i*464:mp+16+(i+1)*464]
        mats.append(dict(tex=struct.unpack_from('<i',g,0x1a4)[0],col=struct.unpack_from('<4f',g,0x180),blend=g[0x16c]&0xf))
    tp,tsz=c['TST0']; texs,_=tst0.parse_ps2(gb[tp:tp+tsz])
    _cache[path]=(gb,sp,objs,mats,texs,{}); return _cache[path]
def texture(path,i):
    gb,sp,objs,mats,texs,tc=load(path)
    if i in tc: return tc[i]
    t=None
    if 0<=i<len(texs):
        d=tst0.decode_ps2(texs[i])
        if d:
            cl=np.array(d['clut'],dtype=np.uint8); t=cl[np.array(d['idx'])].reshape(d['h'],d['w'],4)
    tc[i]=t; return t
def gather(path,pattern):
    """-> list of tris: dict(P (n,3,3) world, UV (n,3,2), C (n,3,4) 0..1, tex image or None, blend)"""
    gb,sp,objs,mats,texs,_=load(path)
    rx=re.compile(pattern,re.I); out=[]; names=[]
    for s in sp:
        if not rx.fullmatch(s['name']): continue
        names.append(s['name'])
        M=np.array(s['im']).reshape(4,4)
        ob=objs[s['obj']]
        for p in ob['parts']:
            mi=p['material'] if p['material']<len(mats) else 0; mt=mats[mi]
            st=emit.ps2_strips(p)
            P=[];UV=[];C=[]
            for strip in st:
                for j in range(len(strip)-2):
                    a,b,cc=strip[j],strip[j+1],strip[j+2]
                    if j%2: a,b=b,a
                    P.append([a[:3],b[:3],cc[:3]]); UV.append([a[3:5],b[3:5],cc[3:5]]); C.append([a[5],b[5],cc[5]])
            if not P: continue
            P=np.array(P,float); h=np.concatenate([P,np.ones(P.shape[:2]+(1,))],2); P=(h@M)[...,:3]
            C=np.array(C,float)
            col=np.clip(C[...,:3]*2/255,0,2); al=np.clip(C[...,3:4]*2/255,0,1)
            if (C[...,:3]==0).all(): col=np.ones_like(col)*np.array(mt['col'][:3])*1.6
            out.append(dict(P=P,UV=np.array(UV,float),C=np.concatenate([col,al],-1),tex=texture(path,mt['tex']),blend=mt['blend'],mat=mi))
    return out,names
