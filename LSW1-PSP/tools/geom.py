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

def ps2_objects(o, chunk_file_off=0):
    """OBJ0 -> list of objects; each object = parts {material, batches} + bounds. Uses obj0.walk."""
    import obj0
    recs,ok,_=obj0.walk(o); objs=[]; cur=None; mat=None
    for r in recs:
        h=r['hdrwords']
        if cur is None or (len(h)>5 and h[5]>0 and cur is not None and len(cur['parts'])>=cur['nparts']):
            cur=dict(parts=[],nparts=h[5] if len(h)>5 and h[5] else 1,hdr=h); objs.append(cur)
            mat=h[14] if len(h)>14 else 0
        cur['parts'].append(dict(material=mat,packet=(r['pk'],r['pk']+r['size']),batches=decode_packet(o,r['pk'],r['pk']+r['size'])))
        tr=r['trailer']
        if tr[1]==0x70 and tr[0]==0: mat=tr[2]
        else: cur['bounds']=struct.unpack('<6f',struct.pack('<6I',*tr[:6]))
    return objs

def _ulp(x):
    import math
    if x==0: return 1/2048
    e=math.floor(math.log2(abs(x))); return 2.0**(e-23)

def decode_packet(o,s,e):
    """walk DMA tags of a part packet; returns batches {'v':[(x,y,z,u,v,(r,g,b,a),adc)],'prog':n}.
    Handles VU programs 768 (V4-16 @3), 786 (V3-16 @262 + packed uv), float (V4-32)."""
    out=[]; p=s; row=(0,0,0,0); C=None; cur={}; mode=0
    fb=lambda f: struct.unpack('<I',struct.pack('<f',f))[0]
    bf=lambda i: struct.unpack('<f',struct.pack('<I',i&0xffffffff))[0]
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
                V.append((x,y,z,u,v,col,adc))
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
                    cur['pos']=[]
                    for k in range(n):
                        x,y,z,w=struct.unpack_from('<hhhH',pl,k*8)
                        if mode==1 and C: cur['pos'].append(tuple(bf(fb(row[t])+q)-C[t+1] for t,q in enumerate((x,y,z)))+(bool(w&0x8000),))
                        else: cur['pos'].append((x/2048,y/2048,z/2048,bool(w&0x8000)))
                elif f=='V3-16' and a==262:
                    c=C if C and C[0]>1 or (C and C[1]>1) else row
                    cur['pos']=[tuple(bf(fb(row[t])+q)-c[t] for t,q in enumerate(struct.unpack_from('<hhh',pl,k*6)))+(False,) for k in range(n)]
                elif f=='V4-32' and a in (3,262) and n>1:
                    cur['pos']=[]
                    for k in range(n):
                        x,y,z=struct.unpack_from('<fff',pl,k*16); w=struct.unpack_from('<I',pl,k*16+12)[0]
                        cur['pos'].append((x,y,z,bool(w&0x8000)))
                        if a==262: cur.setdefault('uvw',[]).append(w)
                elif f=='V2-16' and a==4: cur['uv']=[(x/4096,y/4096) for x,y in (struct.unpack_from('<hh',pl,k*4) for k in range(n))]
                elif f=='V4-16' and a==4:   # uv + second (lightmap) uv
                    q=[struct.unpack_from('<hhhh',pl,k*8) for k in range(n)]
                    cur['uv']=[(x/4096,y/4096) for x,y,_,_ in q]; cur['uv2']=[(z/4096,w/4096) for _,_,z,w in q]
                elif f=='S-32' and a==262 and info['mask']: cur['uvw']=list(struct.unpack_from(f'<{n}I',pl,0))
                elif f=='V4-8' and a in (5,261,6): cur['col']=[tuple(pl[k*4:k*4+4]) for k in range(n)]
            elif name in ('MSCAL','MSCNT'):
                flush(info['imm'] if name=='MSCAL' else 'cnt')
        if qwc==0 or end<=p: break
        p=end
    flush('end')
    return out
