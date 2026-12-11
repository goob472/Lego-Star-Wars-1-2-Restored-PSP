"""PS2 character (.ghg) geometry: part table -> geometry objects -> DMA chains -> skinned batches."""
import struct,sys,os
sys.path.insert(0,os.path.dirname(__file__)); import dmachain,vif
U=lambda b,o: struct.unpack_from('<I',b,o)[0]
def parts(g):
    n=U(g,0x48); pt=U(g,0x4c); nb=U(g,0x18)
    out=[]
    for i in range(n):
        e=struct.unpack_from('<5I',g,pt+i*20)
        P=dict(name=e[0],geoms=[])
        for slot,(arr,single) in enumerate(((e[1],e[2]),(e[3],e[4]))):
            if arr:
                for b in range(nb):
                    gp=U(g,arr+4*b)
                    if gp: P['geoms'].append(dict(lod=slot,bone=b,ptr=gp))
            if single: P['geoms'].append(dict(lod=slot,bone=None,ptr=single))
        out.append(P)
    return out
def geom_meshes(g,gp):
    """geometry object -> list of mesh structs (follow +0xc then the struct's next pointer at +0)"""
    ms=[]; m=U(g,gp+0xc); seen=set()
    while m and m not in seen and m<len(g):
        seen.add(m); ms.append(m); m=U(g,m)
    return ms
def batches(g,mesh):
    chain=U(g,mesh+0xc); pal=[]; out=[]
    for kind,p,info,data in dmachain.walk(g,chain):
        if kind=='ref': pal.append(info['addr']//0x40)
        if kind!='ret': continue
        cur={}
        for off,name,inf,pl in vif.parse(data,0,len(data)):
            if name!='UNPACK': continue
            f,n,a=inf['fmt'],inf['num'],inf['addr']
            if f=='V4-16' and a==3 and n>2: cur['q']=[struct.unpack_from('<hhhh',pl,k*8) for k in range(n)]
            elif f=='V4-8' and a==5: cur['b8']=[tuple(pl[k*4:k*4+4]) for k in range(n)]
            elif f=='V4-8' and a==131: cur['addr']=list(pl[:n*4])
            elif f=='V4-8' and a==56: cur.setdefault('sub',[]).append(tuple(pl[:4]))
            elif f=='V4-32' and a==210: cur['gif']=pl[:16]
        if 'q' in cur:
            q=cur['q']; nv=len(q)//2
            cur['verts']=[(q[2*k],q[2*k+1],cur.get('b8',[None]*nv)[k]) for k in range(nv)]
            cur['palette']=list(pal); out.append(cur)
    return out

import geom as _geom
def skinned_batches(g, mesh):
    """Fully decoded skinned batches of a PS2 character mesh struct (DMA chain at +0xc).
    Vertex slot s = VU matrix slot s, loaded by the chain's ref tags (UNPACK dst 24+s, bone = src addr/0x40).
    TT PSP palettes equal these ref lists exactly (palette ptr at header+8 is relative to header+8).
    Each batch: {'bones':[...], 'strips':[[vertex dict...]]}; vertex dict = pos (PSP s16 units = PS2/2),
    uv (floats), n (normal), w {bone: weight 0..128}."""
    chain=U(g,mesh+0xc)
    if not chain: return []
    slots={}; raw=[]
    for kind,p,info,data in dmachain.walk(g,chain):
        if kind=='ref':
            dst=[inf['addr'] for o_,nm,inf,pl in vif.parse(data,0,len(data)) if nm=='UNPACK']
            s_=(dst[0]-24) if dst else len(slots)
            slots[s_]=info['addr']//0x40; continue
        if kind!='ret': continue
        q=b8=idx=None; nloop=0
        for off,name,inf,pl in vif.parse(data,0,len(data)):
            if name!='UNPACK': continue
            f,n,a=inf['fmt'],inf['num'],inf['addr']
            if f=='V4-16' and a==3 and n>2: q=[struct.unpack_from('<hhhh',pl,k*8) for k in range(n)]
            elif f=='V4-8' and a==5: b8=[tuple(pl[k*4:k*4+4]) for k in range(n)]
            elif f=='V4-8' and a==131: idx=list(pl[:n*4])
            elif f=='V4-32' and a==210: nloop=struct.unpack_from('<Q',pl,0)[0]&0x7fff
        if q and idx is not None:
            refs=[slots.get(i,-1) for i in range(max(slots)+1)] if slots else []
            raw.append((q,b8,idx,nloop,refs))
    # A strip runs on from one batch into the next: the index list is one stream, and bit 0x80 only means that the triangle closing at
    # this vertex is not drawn (it is on the first two vertices of a strip). Until 2026-12-11 every batch started afresh, which lost two
    # triangles at each join (a hole in Qui-Gon's cape, the head showing through hair; 7,500 triangles in 93 LSW1 models).
    out=[]; S=[]; start=0; run=None
    def close(k1):                           # the drawn run ends before k1: strip = two vertices before it .. its last one
        nonlocal run
        if run is not None:
            t=[S[k][1] for k in range(run-2,k1)]
            if (run-2-start)%2: t=[t[0]]+t   # keep the winding
            out[-1]['strips'].append(t)
        run=None
    for q,b8,idx,nloop,refs in raw:
        V=[]
        for k in range(len(q)//2):
            q0,q1=q[2*k],q[2*k+1]; w8=b8[k] if b8 else (255,127,127,0)
            W={}
            for slot,wb in ((q0[3]&0xff,w8[0]),(q1[2]&0xff,w8[1])):
                w=wb-127
                if w>0 and slot<len(refs) and refs[slot]>=0:
                    bone=refs[slot]; W[bone]=W.get(bone,0)+min(128,w)
            V.append(dict(pos=(q0[0]/2,q0[1]/2,q0[2]/2),uv=(q1[0]/4096,q1[1]/4096),
                          n=((q0[3]>>8)/16,(q1[2]>>8)/16,(q1[3]>>8)/16),w=W))
        out.append(dict(bones=sorted({b for v in V for b in v['w']}),strips=[],refs=refs))
        for x in idx[1:1+nloop]:
            vi=(x&0x7f)//3; v=V[vi] if vi<len(V) else None; k=len(S); S.append((x&0x80,v))
            if x&0x80 and (k==0 or not S[k-1][0]): start=k
            if x&0x80 or k<2 or v is None or S[k-1][1] is None or S[k-2][1] is None: close(k)
            elif run is None: run=k
    if out: close(len(S))
    return out


def rigid_batches(g, mesh):
    """Rigid (per-bone) PS2 character mesh: struct +8 -> ordinary VIF packet (scene format)."""
    pk=U(g,mesh+8)
    if not pk or U(g,mesh+0xc): return []
    qwc=struct.unpack_from('<H',g,pk)[0]
    return _geom.decode_packet(g,pk,pk+16+qwc*16)
