"""Geometry decoders: PS2 OBJ0 (VIF/VU1 strips) and PSP DISP (GE lists). Exports .obj for inspection."""
import struct,re,sys,os
sys.path.insert(0,os.path.dirname(__file__)); import vif

def ps2_packets(o):
    """find DMA packets: tag(qwc,id) + 2 VIF NOPs, followed by STROW"""
    out=[]
    for m in re.finditer(rb'\x00{8}\x00\x00\x00\x30',o):
        p=m.start()-8
        if p<0 or p%4: continue
        qwc=struct.unpack_from('<H',o,p)[0]
        if qwc==0: continue
        out.append((p,p+16+qwc*16-8))
    return out

def ps2_batches(o,start,end):
    """decode batches -> list of strips; each strip = list of (pos(x,y,z), uv(u,v), rgba, adc)"""
    batches=[]; cur={}
    for off,name,info,pl in vif.parse(o,start+8,end):
        if name=='UNPACK':
            n=info['num']
            if info['fmt']=='V4-16' and info['addr']==3:
                cur['pos']=[struct.unpack_from('<hhhH',pl,i*8) for i in range(n)]
            elif info['fmt']=='V2-16' and info['addr']==4:
                cur['uv']=[struct.unpack_from('<hh',pl,i*4) for i in range(n)]
            elif info['fmt']=='V4-8' and info['addr']==5:
                cur['col']=[tuple(pl[i*4:i*4+4]) for i in range(n)]
        elif name=='MSCAL' and 'pos' in cur:
            batches.append(cur); cur={}
    return batches

def strips_to_tris(verts):
    """verts: list of (adcflag,...) in PS2 order. ADC set (w&0x8000) => vertex does not close a triangle."""
    tris=[]
    for i in range(2,len(verts)):
        if verts[i]['adc']: continue
        a,b,c=i-2,i-1,i
        tris.append((a,b,c) if i%2==0 else (b,a,c))
    return tris

def ps2_object_meshes(o):
    meshes=[]
    for s,e in ps2_packets(o):
        for b in ps2_batches(o,s,e):
            n=len(b['pos']); vs=[]
            for i in range(n):
                x,y,z,w=b['pos'][i]
                vs.append(dict(p=(x,y,z),uv=b.get('uv',[(0,0)]*n)[i],c=b.get('col',[(128,128,128,128)]*n)[i],adc=bool(w&0x8000)))
            meshes.append(dict(packet=s,verts=vs,tris=strips_to_tris(vs)))
    return meshes

GECMDS={0x01,0x02,0x04,0x10,0x12,0x13,0x14,0x3a,0x3b,0x48,0x49,0x4a,0x4b,0x50,0x53,0x55,0x56,0x57,0x9b,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xd2,0xd3,0xd4,0xdb,0xdc,0xdd,0xde,0xdf,0xe0,0xe1,0xe2,0xe3,0xe6,0xe7}
def psp_meshes(d):
    """scan DISP for VTYPE/VADDR/PRIM; origin = address of the u32 size word preceding the list"""
    w=struct.unpack_from(f'<{len(d)//4}I',d,0); meshes=[]; vtype=None; origin=None; base=0
    for i,x in enumerate(w):
        c=x>>24; a=x&0xffffff
        if c==0x12: vtype=a
        elif c==0x10: base=a
        elif c==0x01 and vtype is not None:
            # origin heuristic: nearest preceding small word (list header) before first TEXSCALE (0x48)
            if origin is None or i*4-origin>0x4000:
                j=i
                while j>0 and (w[j-1]>>24) in GECMDS: j-=1
                origin=(j-1)*4
            va=(a-(1<<24) if a&0x800000 else a)+origin; pending=va
        elif c==0x04 and vtype==0x116:
            n=a&0xffff; prim=(a>>16)&7; vs=[]
            if not (0<=pending and pending+n*12<=len(d)): meshes.append(dict(at=i*4,bad=True,verts=[],tris=[])); continue
            for k in range(n):
                u,v,col,x_,y_,z_=struct.unpack_from('<hhHhhh',d,pending+k*12); vs.append(dict(p=(x_,y_,z_),uv=(u,v),c=col,adc=False))
            tris=[(k,k+1,k+2) if k%2==0 else (k+1,k,k+2) for k in range(n-2)] if prim==4 else [(k,k+1,k+2) for k in range(0,n-2,3)]
            meshes.append(dict(at=i*4,verts=vs,tris=tris)); pending+=n*12
        elif c==0x0b: origin=None
    return meshes

def write_obj(meshes,path,scale=1/4096):
    with open(path,'w') as f:
        base=1
        for k,m in enumerate(meshes):
            f.write(f'o m{k}\n')
            for v in m['verts']: f.write('v %f %f %f\n'%tuple(c*scale for c in v['p']))
            for t in m['tris']: f.write('f %d %d %d\n'%tuple(base+i for i in t))
            base+=len(m['verts'])

def _chain_ok(o,pk,size):
    """a DMA chain of cnt (1) tags closed by a ret (6) / end (7) tag that is exactly `size` bytes long"""
    q=pk; e=pk+size
    if size<=0 or size%16 or e>len(o): return False
    while q<e:
        t=struct.unpack_from('<I',o,q)[0]; tid=(t>>28)&7
        q+=16+(t&0xffff)*16
        if tid in (6,7): return q==e
        if tid!=1: return False
    return False

def _is_layout2(h):
    """Header words h (from the record's start) open LSW1's second object layout: {0,0,0,0, 2, nparts, 0,0} and the
    first part's {material, flag (0/1), ., size}; the first part's material is then word 8."""
    return len(h)>=10 and tuple(h[:5])==(0,0,0,0,2) and h[6]==h[7]==0 and h[9]<=1

def walk_obj0(o):
    """obj0.walk plus LSW1's second object layout (podrace/dogfight/cruiser vehicles): an 8-word header
    {0,0,0,0, 2, nparts, 0,0}, then per part {material, flag, 0, size} + a DMA chain of `size` bytes with no
    trailer between parts, and the bounds trailer after the last part. obj0.walk took the first {material,..}
    record for a trailer and lost sync: whole objects vanished (podrace_intro 155 of 189, dogfight_a 429 of
    666) or single parts were dropped and others got the wrong material/bounds (podrace_a/b, cruiser_g)."""
    import obj0
    p=0x10; recs=[]
    while p<len(o)-0x20:
        w=struct.unpack_from('<10I',o,p) if p+0x30<=len(o) else ()
        if _is_layout2(w) and 0<w[5]<1024:
            q=p+0x20; parts=[]
            for k in range(w[5]):
                m,f,z,sz=struct.unpack_from('<4I',o,q)
                if z or f>1 or not _chain_ok(o,q+16,sz): parts=None; break
                parts.append((q,m,sz)); q+=16+sz
            if parts:
                for k,(q0,m,sz) in enumerate(parts):
                    hs=p if k==0 else q0
                    recs.append(dict(hdr=hs,pk=q0+16,size=sz,hdrwords=struct.unpack_from(f'<{(q0+12-hs)//4}I',o,hs),
                                     trailer=None,mat=m))
                recs[-1]['trailer']=struct.unpack_from('<8I',o,q); p=q+0x20
                continue
        pk,size=obj0.find_packet(o,p)
        if pk is None: return recs,False,p
        recs.append(dict(hdr=p,pk=pk,size=size,hdrwords=struct.unpack_from(f'<{(pk-4-p)//4}I',o,p),trailer=struct.unpack_from('<8I',o,pk+size)))
        p=pk+size+0x20
    return recs,p==len(o),p

def _fl(w): return struct.unpack('<f',struct.pack('<I',w&0xffffffff))[0]

def _node_headers(h):
    """16-word geometry-less object headers in front of a record header: LOD nodes {2,0,0,0,2,0, dist, dist^2,
    bounds x6, 0,0} and null nodes {0,0,0,0,2,0, 0...}. Each is an object of its own in the OBJ0 count."""
    out=[]; k=0
    while len(h)-k>=16 and tuple(h[k:k+6]) in ((2,0,0,0,2,0),(0,0,0,0,2,0)):
        out.append(dict(kind='lod' if h[k]==2 else 'null',dist=_fl(h[k+6]),dist2=_fl(h[k+7]))); k+=16
    return out,k

def ps2_objects(o, chunk_file_off=0):
    """OBJ0 -> list of objects; each object = parts {material, batches} + bounds. Uses walk_obj0.
    An object is the run of records up to the one whose trailer holds the bounds (the others hold
    {0, 0x70, next material}); LOD/null node headers in front of a record are objects without geometry
    (with them the object count matches the OBJ0 header in all 138 LSW1 scenes; grouping by the part count
    h[5] skipped them, so every later object index was shifted: gungan_a/b/c/e, gungan_intro2,
    retake_intro1, dogfight_a drew other objects' geometry at their instances).
    A LOD node takes the parts of its most detailed member (the closest view on PS2): members are the
    following objects up to the first one without a switch distance."""
    recs,ok,_=walk_obj0(o); objs=[]; cur=None; mat=None
    for r in recs:
        h=r['hdrwords']
        if cur is None:
            nodes,k=_node_headers(h)
            # LOD (LSW1 0x1204a8 loader / 0x14f610 draw): object flag bit 1 (header word 0) = "has a switch distance and
            # the next object of the file is its nearer LOD"; dist2 (header word 7) = squared distance from which on this
            # object is the one drawn; lod_origin (header word 8 bit 0) = measured to the instance origin
            for nd in nodes: objs.append(dict(parts=[],nparts=0,hdr=(),node=nd['kind'],dist=nd['dist'],
                                              lod_flag=nd['kind']=='lod',dist2=nd['dist2'],lod_origin=0))
            hh=h[k:]
            cur=dict(parts=[],nparts=hh[5] if len(hh)>5 and hh[5] else 1,hdr=hh,
                     dist=_fl(hh[6]) if len(hh)>7 and hh[4]!=2 else 0.0,
                     lod_flag=bool(len(hh)>8 and hh[4]!=2 and hh[0]&2),dist2=_fl(hh[7]) if len(hh)>8 and hh[4]!=2 else 0.0,
                     lod_origin=(hh[8]&1) if len(hh)>8 and hh[4]!=2 else 0); objs.append(cur)
            # the first part's material: header word 14; in LSW1's second object layout ({0,0,0,0,2, nparts,0,0} then per part
            # {material, flag, ., size}, see walk_obj0) it is word 8. walk_obj0 only takes that layout as such when nothing is in
            # front of it and its third word is 0; behind LOD node headers (retake_intro1's 665 grass and fern billboards,
            # gungan_intro2) or with another third word (kamino_d) the header was read as the first layout, too short for
            # word 14, so those objects got material 0 (an opaque one: solid panels, #112).
            if len(hh)>14: mat=hh[14]
            elif _is_layout2(hh): mat=hh[8]
            else: mat=0
        if 'mat' in r: mat=r['mat']
        cur['parts'].append(dict(material=mat,packet=(r['pk'],r['pk']+r['size']),batches=decode_packet(o,r['pk'],r['pk']+r['size'])))
        tr=r['trailer']
        if tr is None: continue
        if tr[1]==0x70 and tr[0]==0: mat=tr[2]
        else: cur['bounds']=struct.unpack('<6f',struct.pack('<6I',*tr[:6])); cur=None
    ntri=lambda ob: sum(max(0,len(b['v'])-2) for p in ob['parts'] for b in p['batches'])
    for k,ob in enumerate(objs):
        if ob.get('node')!='lod': continue
        mem=[]
        for j in range(k+1,len(objs)):
            if objs[j].get('node'): continue
            mem.append(j)
            if not objs[j]['dist']: break
        if mem:
            j=max(mem,key=lambda q: (ntri(objs[q]),q))
            ob['lod_member']=j
            if os.environ.get('GEN_LOD')=='1':
                # the node stays empty (LSW1 draws nothing from its distance on); its bounds are the union of the
                # chain, as the LSW1 loader merges them into the chain head (0x1204a8)
                bs=[objs[q]['bounds'] for q in mem if 'bounds' in objs[q]]
                if bs: ob['bounds']=tuple(min(b[i] for b in bs) for i in range(3))+tuple(max(b[i] for b in bs) for i in range(3,6))
                continue
            ob['parts']=objs[j]['parts']
            if 'bounds' in objs[j]: ob['bounds']=objs[j]['bounds']
    return objs

def lod_chain(objs,k):
    """LSW1 LOD chain that an instance of object k walks (0x14f610): [(object, dist2)], far to near; the last
    element has dist2 0 (drawn whenever reached). None when object k has no switch distance."""
    if k>=len(objs) or not objs[k].get('lod_flag'): return None
    ch=[]; j=k
    while j<len(objs)-1 and objs[j].get('lod_flag') and objs[j].get('dist2',0.0)>0.0:
        ch.append((j,objs[j]['dist2'])); j+=1
    ch.append((j,0.0))
    return ch if len(ch)>1 else None

def _ulp(x):
    import math
    if x==0: return 1/2048
    return 2.0**(math.frexp(x)[1]-24)                   # frexp: the exponent + 1, exact

def decode_packet(o,s,e):
    """walk DMA tags of a part packet; returns batches {'v':[(x,y,z,u,v,(r,g,b,a),adc)],'prog':n}.
    Handles VU programs 768 (V4-16 @3), 786 (V3-16 @262 + packed uv), float (V4-32)."""
    out=[]; p=s; row=(0,0,0,0); C=None; cur={}; mode=0
    def on_row(q,row,c,n):
        """[(x,y,z,flag)] -> positions: the row register's float bits + the integers, as a float, - the centre"""
        a,b,d=struct.unpack('<3I',struct.pack('<3f',*row[:3])); W=[]; adc=[]; c0,c1,c2=c[:3]
        for x,y,z,f in q: W+=((a+x)&0xffffffff,(b+y)&0xffffffff,(d+z)&0xffffffff); adc.append(bool(f))
        return [(x-c0,y-c1,z-c2,f) for (x,y,z),f in zip(struct.iter_unpack('<3f',struct.pack('<%dI'%(3*n),*W)),adc)]
    def flush(prog):
        nonlocal cur
        P=cur.get('pos')
        if P:
            V=[]
            for i in range(len(P)):
                x,y,z,adc=P[i]
                if 'uv' in cur and i<len(cur['uv']): u,v=cur['uv'][i]
                elif 'uvw' in cur and i<len(cur['uvw']):
                    w=cur['uvw'][i]; hi=(w>>16)&0xffff; lo=w&0xffff
                    hi=hi-0x10000 if hi&0x8000 else hi; vv=lo&0x7fff; vv=vv-0x8000 if vv&0x4000 else vv
                    u,v=hi/4096,vv/2048; adc=adc or bool(lo&0x8000)
                else: u=v=0.0
                col=cur['col'][i] if 'col' in cur and i<len(cur['col']) else (64,64,64,128)
                # MATFIX (2026-12-08): PS2 vertex normal (program 768 float format: q0.w = nx, q1.zw = ny,nz ITOF12),
                # as the PS2 gloss/env VU program 0x3161c0 reads it; 8th element, only when the data carry it
                nr=cur['nrm'][i] if 'nrm' in cur and i<len(cur['nrm']) else None
                V.append((x,y,z,u,v,col,adc)+((nr,) if nr else ()))
            out.append(dict(v=V,prog=prog))
        cur={}
    while p<e:
        qwc=struct.unpack_from('<H',o,p)[0]
        end=min(e,p+16+qwc*16)
        for off,name,info,pl in vif.parse(o,p+8,end):
            if name=='STROW': row=struct.unpack('<4f',pl)
            elif name=='STMOD': mode=info['imm']
            elif name=='UNPACK':
                n=info['num']; a=info['addr']; f=info['fmt']
                # VU1 triple-buffers batches at 256/512/768: fold 512+ onto the 256 layout (only the first
                # buffer's batches were decoded before -> parts lost ~2/3 of their geometry)
                if a>=512: a=256+(a&0xff)
                if f=='V4-32' and n==1 and a in (2,257): C=struct.unpack_from('<4f',pl)
                elif f=='V4-16' and a==3:
                    # STMOD 1 (offset): VIF adds the row register's float bits as integers -> pos = float(row+q) - C[1:4]
                    # (C = V4-32 @2). Plain /2048 left these parts 8-12x too large (floating giant decals).
                    q=struct.iter_unpack('<hhhH',pl[:n*8])
                    if mode==1 and C: cur['pos']=on_row(((x,y,z,w&0x8000) for x,y,z,w in q),row,C[1:4],n)
                    else: cur['pos']=[(x/2048,y/2048,z/2048,bool(w&0x8000)) for x,y,z,w in q]
                elif f=='V3-16' and a==262:
                    # centre = the V4-32 @257 vector of the batch (VU 786 subtracts it). The old guess (row unless a
                    # C component > 1) left 173 batches around the origin, off by up to the full C-row difference
                    # (rescue_outro obj 257, cruiser_outro2, maul_d, ...): with C every vertex of all 58,284 LSW1
                    # V3-16 batches lies inside its object's OBJ0 bounds, with the row 53,915 batches do not
                    cur['pos']=on_row(((x,y,z,0) for x,y,z in struct.iter_unpack('<hhh',pl[:n*6])),row,C if C else row,n)
                elif f=='V4-32' and a in (3,262) and n>1:
                    cur['pos']=[]
                    for k in range(n):
                        x,y,z=struct.unpack_from('<fff',pl,k*16); w=struct.unpack_from('<I',pl,k*16+12)[0]
                        cur['pos'].append((x,y,z,bool(w&0x8000)))
                        if a==3: cur.setdefault('nx',[]).append(struct.unpack_from('<f',pl,k*16+12)[0])   # MATFIX: raw w = nx
                        if a==262: cur.setdefault('uvw',[]).append(w)
                elif f=='V2-16' and a==4: cur['uv']=[(x/4096,y/4096) for x,y in struct.iter_unpack('<hh',pl[:n*4])]
                elif f=='V4-16' and a==4:   # uv + second (lightmap) uv
                    q=list(struct.iter_unpack('<hhhh',pl[:n*8]))
                    cur['uv']=[(x/4096,y/4096) for x,y,_,_ in q]; cur['uv2']=[(z/4096,w/4096) for _,_,z,w in q]
                    if 'nx' in cur:   # MATFIX: zw = ny,nz (VU ITOF12 after the VIF offset mode adds the row as integers)
                        rz,rw=(struct.unpack('<2i',struct.pack('<2f',*row[2:4])) if mode==1 else (0,0))
                        cur['nrm']=[(cur['nx'][k],(z+rz)/4096,(w+rw)/4096) for k,(_,_,z,w) in enumerate(q) if k<len(cur['nx'])]
                elif f=='S-32' and a==262 and info['mask']: cur['uvw']=list(struct.unpack_from(f'<{n}I',pl,0))
                elif f=='V4-8' and a in (5,261,6): cur['col']=list(struct.iter_unpack('4B',pl[:n*4]))
                # VU 772/774 sprites (STCYCL 0x103 triples): centre V3-32 @4, size V2-32 @5 (774: half width, half
                # height; 772: clip-space half extents), RGBA V4-8 @6
                elif f=='V3-32' and a==4: cur['spos']=[struct.unpack_from('<3f',pl,k*12) for k in range(n)]
                elif f=='V2-32' and a==5: cur['ssz']=[struct.unpack_from('<2f',pl,k*8) for k in range(n)]
            elif name=='MSCAL' and info['imm'] in (772,774) and 'spos' in cur:
                # one VU call = one sprite batch (774 reuses the first sprite's r.y*w for the whole call)
                P=cur['spos']; Z=cur.get('ssz',[(0.0,0.0)]*len(P)); C_=cur.get('col',[(128,128,128,128)]*len(P))
                out.append(dict(v=[],prog=info['imm'],sprites=[(P[k],Z[k],C_[k]) for k in range(min(len(P),len(Z),len(C_)))]))
                cur={}
            elif name in ('MSCAL','MSCNT'):
                flush(info['imm'] if name=='MSCAL' else 'cnt')
        if qwc==0 or end<=p: break
        p=end
    flush('end')
    return out
