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
    out=[]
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
        strips=[]; cur=[]
        for x in idx[1:1+nloop]:
            vi=(x&0x7f)//3
            if x&0x80 and len(cur)>=3:           # restart: first two vertices of a new strip carry the flag
                strips.append(cur); cur=[]
            elif x&0x80 and cur and not prev_flag:
                strips.append(cur) if len(cur)>=3 else None; cur=[]
            prev_flag=bool(x&0x80)
            if vi<len(V): cur.append(V[vi])
        if len(cur)>=3: strips.append(cur)
        out.append(dict(bones=sorted({b for v in V for b in v['w']}),strips=strips,refs=refs))
    return out


def rigid_batches(g, mesh):
    """Rigid (per-bone) PS2 character mesh: struct +8 -> ordinary VIF packet (scene format)."""
    pk=U(g,mesh+8)
    if not pk or U(g,mesh+0xc): return []
    qwc=struct.unpack_from('<H',g,pk)[0]
    return _geom.decode_packet(g,pk,pk+16+qwc*16)
