"""PS2 OBJ0 part -> PSP DISP mesh (GE list, VTYPE 0x116), and DISP mesh replacement."""
import math, struct, os,sys,os
sys.path.insert(0,os.path.dirname(__file__))
import geom,disp,fastlib

def f24(x): return struct.unpack('<I',struct.pack('<f',x))[0]>>8

def part_vertices(part):
    """-> list of strips; each strip = list of (x,y,z,u,v,(r,g,b,a)) floats (positions in PS2 raw int units)."""
    strips=[]
    for bt in part['batches']:
        if 'pos' in bt:   # program 768
            P=bt['pos']; UV=bt.get('uv',[(0,0)]*len(P)); C=bt.get('col',[(64,64,64,128)]*len(P))
            V=[(p[0],p[1],p[2],UV[i][0]/4096,UV[i][1]/4096,C[i],bool(p[3]&0x8000)) for i,p in enumerate(P)]
        else:             # program 786: V3-16 pos, packed uv word (hi=u*4096, lo15=v*2048, bit15=ADC)
            P=bt['pos3']; W=bt.get('uvw',[0]*len(P)); C=bt.get('col',[(64,64,64,128)]*len(P))
            V=[]
            for i,p in enumerate(P):
                w=W[i]; lo=w&0xffff; hi=(w>>16)&0xffff
                if hi&0x8000: hi-=0x10000
                vv=lo&0x7fff
                if vv&0x4000: vv-=0x8000
                V.append((p[0],p[1],p[2],hi/4096,vv/2048,C[i],bool(lo&0x8000)))
        # split at ADC: a strip starts where two consecutive verts have ADC set
        i=0; n=len(V)
        while i<n-2:
            if V[i][6] and V[i+1][6]:
                j=i+2
                while j<n and not V[j][6]: j+=1
                if j-i>=3:
                    s=V[i:j]
                    if i%2: s=[s[0]]+s   # keep winding parity
                    strips.append(s)
                i=j
            else: i+=1
    return strips

def col5551(c):
    r,g,b,a=[min(255,x*2) for x in c]
    return (r>>3)|((g>>3)<<5)|((b>>3)<<10)|((1 if a>=128 else 0)<<15)

def build_mesh(strips, header, axis_map):
    """header: bytes copied from the original mesh (s1..vstart). axis_map(x,y,z)->(sx,sy,sz) s16.
    returns (block bytes, origin offset within block)"""
    us=[v[3] for s in strips for v in s] or [0]; vs=[v[4] for s in strips for v in s] or [0]
    u0,u1,v0,v1=min(us),max(us),min(vs),max(vs); su=(u1-u0) or 1.0; sv=(v1-v0) or 1.0
    vb=bytearray(); counts=[]
    for s in strips:
        for x,y,z,u,v,c,_ in s:
            X,Y,Z=axis_map(x,y,z)
            vb+=struct.pack('<hhHhhh',int(round((u-u0)/su*32767)),int(round((v-v0)/sv*32767)),col5551(c),X,Y,Z)
        counts.append(len(s))
    blk=bytearray(header)+vb
    origin=len(blk); size=origin  # size word = origin - header start
    L=[0x48<<24|f24(su),0x49<<24|f24(sv),0x4a<<24|f24(u0),0x4b<<24|f24(v0),0x12000116]
    va=len(header)
    for n in counts:
        rel=(va-origin)&0xffffff
        L+=[0x10ff0000,0x01000000|rel,0x04040000|n]; va+=n*12
    L.append(0x0b000000)
    blk+=struct.pack('<I',size)+struct.pack(f'<{len(L)}I',*L)
    return bytes(blk),origin

def set_record_target(d,rec_at,tgt):
    v=(tgt-rec_at)&0xffffffff
    d[rec_at+2]=v>>24; d[rec_at+4]=v&0xff; d[rec_at+5]=(v>>8)&0xff; d[rec_at+6]=(v>>16)&0xff

def ps2_strips(part, normals=False):
    """PS2 part -> strips of float verts (x,y,z,u,v,(r,g,b,a)), split at ADC, winding preserved.
    ADC on vertex k means triangle (k-2,k-1,k) is not drawn. Every maximal run of drawn triangles k0..k1 becomes the
    strip V[k0-2..k1]. (Splitting only at ADC pairs dropped everything after a lone ADC vertex - half-missing doors.)"""
    out=[]
    for bt in part['batches']:
        V=bt['v']; n=len(V); k=2
        while k<n:
            if V[k][6]: k+=1; continue
            k0=k
            while k<n and not V[k][6]: k+=1
            i=k0-2
            s=[v[:6]+v[7:8] if normals else v[:6] for v in V[i:k]]   # MATFIX: normals=True adds the PS2 data normal (7th)
            if i%2: s=[s[0]]+s   # keep winding parity
            out.append(s)
    return out

def _normals(strips, orient=None):
    import math
    acc={}
    def key(v): return (round(v[0],4),round(v[1],4),round(v[2],4))
    for s in strips:
        for k in range(2,len(s)):
            a,b,c=(s[k-2],s[k-1],s[k]) if k%2==0 else (s[k-1],s[k-2],s[k])
            ux,uy,uz=b[0]-a[0],b[1]-a[1],b[2]-a[2]; vx,vy,vz=c[0]-a[0],c[1]-a[1],c[2]-a[2]
            n=(uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx)
            for v in (a,b,c):
                t=acc.setdefault(key(v),[0,0,0]); t[0]+=n[0]; t[1]+=n[1]; t[2]+=n[2]
    import os
    sgn=-1.0 if os.environ.get('GEN_FLIPN')=='1' else 1.0
    def get(v):
        t=acc.get(key(v),[0,1,0]); l=math.sqrt(sum(x*x for x in t)) or 1
        n=[sgn*x/l for x in t]
        if orient:   # orient=(centre, +1 outward / -1 inward)
            c,d=orient; to=[v[i]-c[i] for i in range(3)]
            if sum(n[i]*to[i] for i in range(3))*d<0: n=[-x for x in n]
        return tuple(n)
    return get

def as_is(x, y, z): return (x, y, z)

def _sphere(P, xform):
    P=[xform(*q) for q in P]; c=[(min(q[i] for q in P)+max(q[i] for q in P))/2 for i in range(3)]
    return [*c, math.sqrt(max(sum((q[i]-c[i])*(q[i]-c[i]) for i in range(3)) for q in P))*1.001+1e-5]

def _slots(cmds):
    """state commands as three-word slots of the clipper (encode_mesh). Its copy of a list turns the third word into w | 0x04000000 and it reads
    a corner count from its low half: only a command that both leave alone may stand there. The two of a depth lift come first, side by side"""
    out=[]
    for c in sorted(cmds, key=lambda c: c>>24 not in (0x44,0x47)):
        if out and 0 in out[-1][:2]: out[-1][out[-1].index(0)]=c
        elif out and not out[-1][2] and c>>26&1 and not c&0xffff: out[-1][2]=c
        else: out.append([c,0,0])
    return out

def share_corners(blk, org, own, base, at):
    """blk (encode_mesh, to be put at base) without its first own bytes of corners: they are at the address at. -> (block, origin)"""
    n=org-own; L=[]; i=org+4; far=0
    while True:
        w=struct.unpack_from('<I',blk,i)[0]; i+=4
        if w>>24==0x01:
            va=org+(w&0xffffff)-0x1000000; va=at+va-0x44 if va<0x44+own else base+va-own; w=0x01000000|((va-base-n)&0xffffff); far=max(far,abs(va-base-(i-own)))
        L.append(w)
        if w>>24==0x0b: break
    b=bytearray(blk[:0x44]+blk[0x44+own:org]+struct.pack('<I',n)+struct.pack('<%dI'%len(L),*L)+blk[i:])
    if struct.unpack_from('<I',b,0x14)[0]: struct.pack_into('<i',b,0x18,struct.unpack_from('<i',b,0x18)[0]-own)
    return bytes(b),n,far

def encode_mesh(strips, vtype, header, xform, orient=None, notex=False, extra_pre=(), extra_post=(), clip=None, rgb1x=False, segs=None, places=None):
    """Build a PSP mesh block in the given vtype (0x116 / 0x19e / 0x1a2 family).
    xform(x,y,z)->(X,Y,Z) in target units (s16 for pos fmt 2, float for pos fmt 3).
    rgb1x: vertex RGB as it is (alpha still x2). The PS2 GS doubles the vertex colour (0x80 = 1.0) only when it
    modulates a texture; an untextured prelit mesh shows its 0..255 colour as it is (TT's own LSW2 PSP conversion:
    textured x2, untextured x1)."""
    import disp
    vsz,F=disp.vlayout(vtype)
    us=[v[3] for s in strips for v in s] or [0]; vs_=[v[4] for s in strips for v in s] or [0]
    u0,u1,v0,v1=min(us),max(us),min(vs_),max(vs_); su=(u1-u0) or 1.0; sv=(v1-v0) or 1.0
    blk=bytearray(header); va0=len(blk); counts=[]; spheres=[]; todo=strips
    if fastlib.lib and xform is as_is and set(F)<={'uv','c','n','p'} and F['p'][1]=='f' and F.get('uv',(0,'h'))[1] in 'hf' and os.environ.get('GEN_FLIPN')!='1':
        r=fastlib.mesh(strips, F, vsz, (u0,su,v0,sv), orient, rgb1x, os.environ.get('GEN_DATA_NORMALS','1')=='1')
        if r: blk+=r[0]; spheres=r[1]; counts=[len(s) for s in strips]; todo=()
    nrm=_normals(strips, orient) if 'n' in F and todo else None
    for s in todo:
        pts=[]
        for vx in s:
            x,y,z,u,v,c=vx[:6]   # MATFIX: vx[6] = PS2 data normal when present
            rec=bytearray(vsz)
            if 'uv' in F:
                o,f,_=F['uv']
                if f=='h': struct.pack_into('<hh',rec,o,int(round((u-u0)/su*32767)),int(round((v-v0)/sv*32767)))
                elif f=='f': struct.pack_into('<ff',rec,o,u,v)
            if 'c' in F:
                o,f,_=F['c']
                if f=='H': struct.pack_into('<H',rec,o,col5551((c[0]>>1,c[1]>>1,c[2]>>1,c[3]) if rgb1x else c))   # col5551 doubles (exact at 5 bits)
                else:
                    r,g,b,a=[min(255,q*2) for q in c]
                    if rgb1x: r,g,b=[min(255,q) for q in c[:3]]                  # 8888: the PS2 value as it is
                    struct.pack_into('<I',rec,o,r|(g<<8)|(b<<16)|(a<<24))
            if 'n' in F:
                o,f,_=F['n']; n=vx[6] if len(vx)>6 and os.environ.get('GEN_DATA_NORMALS','1')=='1' else nrm((x,y,z))   # MATFIX
                if f=='b': struct.pack_into('<bbb',rec,o,*[max(-127,min(127,int(q*127))) for q in n])
                elif f=='h': struct.pack_into('<hhh',rec,o,*[max(-32768,min(32767,int(q*32767))) for q in n])   # MATFIX: data normals may exceed 1
                else: struct.pack_into('<fff',rec,o,*n)
            o,f,_=F['p']; X,Y,Z=xform(x,y,z)
            if f=='h':
                q3=[max(-32768,min(32767,int(round(q)))) for q in (X,Y,Z)]; struct.pack_into('<hhh',rec,o,*q3); pts.append([q/32768.0 for q in q3])
            else: struct.pack_into('<fff',rec,o,X,Y,Z); pts.append([X,Y,Z])
            blk+=rec
        counts.append(len(s))
        # bounding sphere of the strip in the vertex's own units (the engine's guard-band clipper, BOOT 0x3ea24)
        cc=[(min(q[i] for q in pts)+max(q[i] for q in pts))/2 for i in range(3)] if pts else [0.0,0.0,0.0]
        spheres.append(cc+[max([math.sqrt(sum((q[i]-cc[i])*(q[i]-cc[i]) for i in range(3))) for q in pts] or [0.0])*1.001+1e-5])
    blk+=b'\x00'*((-len(blk))%4)
    origin=len(blk)
    # The engine patches a mesh list at fixed offsets from its origin (size word, 0x48-0x4b, VTYPE at +0x14, first
    # BASE/VADDR/PRIM at +0x18..+0x20; BOOT zeroes +0x1c..+0x24 when they are not where it expects). Keep that native
    # layout: extra state commands go after the first strip, which is a degenerate dummy when there are any
    # (they used to sit in front, so every converted mesh lost its first strip: half-drawn door panels).
    pre=[]; post=[]
    if os.environ.get('GEN_CULL','0')!='1':
        # PS2 has no back-face culling and LSW1's world winding is not consistent (holes in floors, mirrored
        # reflection instances): draw converted meshes two-sided, then restore the engine's cull state (on).
        pre.append(0x1d000000); post.append(0x1d000001)
    if notex:
        pre.append(0x1e000000); post.append(0x1e000001)
    pre+=list(extra_pre); post+=list(extra_post)   # MATFIX: per-material GE state the material list cannot express
    L=[0x48<<24|f24(su),0x49<<24|f24(sv),0x4a<<24|f24(u0),0x4b<<24|f24(v0),0x12000000|vtype]
    # Engine guard-band clipper (BOOT 0x3404c -> 0x3ed4c -> 0x3ea24, on for instances with t48 bit 1): it reads the
    # strips as contiguous three-word slots from origin+0x18 and one sphere per slot. State commands become slots of
    # their own, two or three in each (_slots): count 0, so the clipper skips them and its replacement list replays them.
    # GEN_CLIP=0 gives the old layout (state words packed, no slot table).
    # clip=False: character models (ghg2phg) keep the plain layout: their meshes are not level-scene meshes (own lists,
    # skinning tables after each list) and the slot / sphere layout was never meant for them.
    CLIP=(os.environ.get('GEN_CLIP','1')=='1') if clip is None else bool(clip)
    def state(cs):
        for w in _slots(cs) if CLIP else [cs]: L.extend(w); S.append(None)
    S=[]; at_=[]
    va=va0
    for k,n in enumerate(counts):
        # dummy: 3x vertex 0. BOOT 0x34b80 zeroes the FIRST strip of a mesh whose vertex address is not 16-byte aligned
        # (the 0x44-byte header puts it at +4), so it is always emitted, also when there are no state commands
        # (GEN_CULL=1 used to lose the first real strip again)
        if k==0:
            L+=[0x10ff0000,0x01000000|((va-origin)&0xffffff),0x04040003]; S.append(None)
            if pre: state(pre)
        if segs is None: L+=[0x10ff0000,0x01000000|((va-origin)&0xffffff),0x04040000|n]; S.append(spheres[k])
        else: at_.append(va)
        va+=n*vsz
    now=[]
    for s_,k,n,cmds,fresh in segs or ():
        # part of a strip, drawn with the states cmds (lifts.py): corners k .. k+n+1 of strip s_. States that stay are not repeated,
        # but for fresh ones: those are changed in game; places gets where the two depth commands stand in the mesh (words)
        if fresh: now=[]; places.append(1+len(L))
        new=[c_ for c_ in cmds if c_ not in now]
        if new: state(new); now=[x for x in now if all(x>>24!=c_>>24 for c_ in new)]+new
        L+=[0x10ff0000,0x01000000|((at_[s_]+k*vsz-origin)&0xffffff),0x04040000|(n+2)]
        S.append(spheres[s_] if n+2==counts[s_] else _sphere([v[:3] for v in strips[s_][k:k+n+2]],xform))
    if post: state(post)
    L.append(0x0b000000)
    blk+=struct.pack('<I',origin)+struct.pack(f'<{len(L)}I',*L)
    if CLIP and counts:
        # header +0x14 = slots, +0x18 -> 16 bytes per slot {centre, radius}; a slot the clipper must leave alone
        # (the dummy, the state slots) has radius 0 at the origin: its test `z <= 1.38 r` fails in front of the camera
        tab=len(blk)
        for sp in S: blk+=struct.pack('<4f',*(sp or (0.0,0.0,0.0,0.0)))
        struct.pack_into('<I',blk,0x14,len(S)); struct.pack_into('<i',blk,0x18,tab-0x18)
    return bytes(blk),origin
