"""TST0 (texture set) chunk codecs for TT NU20 scenes.
PS2 (.gsc/.ghg): per texture: u32 size, u32 padLen, pad, then `size` bytes starting with a
  16-byte desc, followed by DMA/VIF/GIF packets uploading CLUT then pixels (PSMT4/PSMT8, linear).
PSP (.psc/.phg): u32 count, count*10 u32 records {tfmt(GE), bpp, clutfmt(GE), 1, w, h, mipCount, hdrRel, hdrRel2, clutRel}
  (offsets are relative to the address of the field). Pixel rows are padded to 16 bytes; 32-bit CLUT."""
import struct, os
from collections import Counter
def _rgba_from_ps2(c):  # PS2 alpha 0..0x80
    r,g,b,a=c; return (r,g,b,min(255,a*2))
def _csm1(i):  # PS2 8-bit CLUT index swizzle
    return (i&~0x18)|((i&0x08)<<1)|((i&0x10)>>1)
def parse_ps2(chunk, base=0):
    """returns list of dict(w,h,bpp,pixels(list of idx),clut(list rgba)) and raw desc"""
    tag,sz,n,_=struct.unpack_from('<4sIII',chunk,base); p=base+16; out=[]
    for k in range(n):
        dsize,padlen=struct.unpack_from('<II',chunk,p); start=p+8+padlen
        tex=_parse_ps2_tex(chunk[start:start+dsize]); out.append(tex); p=start+dsize
    return out,p
def _parse_ps2_tex(d):
    desc=d[:16]; uploads=[]; q=16
    # scan GIF tags: find A+D (regs==0xe) w/ TRXREG followed by IMAGE tag
    trx=None
    while q+16<=len(d):
        lo,hi=struct.unpack_from('<QQ',d,q)
        nloop=lo&0x7fff; flg=(lo>>58)&3; nreg=(lo>>60)&0xf
        if flg==0 and nreg==1 and (hi&0xf)==0xe and 0<nloop<16 and (lo>>15)&1:
            for j in range(nloop):
                val,reg=struct.unpack_from('<QQ',d,q+16+16*j)
                if reg==0x52: trx=(val&0xfff,(val>>32)&0xfff)
            q+=16+16*nloop; continue
        if flg==2 and nloop>0 and trx:
            # first upload = the CLUT (PSMCT32), unless the texture is direct colour (psm PSMCT32/24/16, one upload)
            psm=desc[13] if uploads or desc[13] in (0,1,2) else 0
            bpp={0:32,1:24,2:16,0x13:8,0x14:4}.get(psm,32)
            n=trx[0]*trx[1]*bpp//8
            if nloop*16>=n:     # the usual case (the tag can count more qwords than the transfer: CLUTs say 128 for 64)
                uploads.append((trx,d[q+16:q+16+n])); q+=16+((n+15)&~15); trx=None; continue
            # a short IMAGE packet (nloop qwords): take those, then the IMAGE packets that continue the transfer, each
            # after its DMA tag + VIF DIRECT qword. Reading the transfer as one block took those qwords as pixels: the
            # 1024-wide textures (legal screens, Dogfight_A, Cruiser outro, Episode II ending; packets of 32000 qwords)
            # were shifted 32 bytes per packet.
            pd=d[q+16:q+16+nloop*16]; q+=16+nloop*16
            while len(pd)<n and q+32<=len(d):
                if struct.unpack_from('<I',d,q+12)[0]>>24 in (0x50,0x51): q+=16      # DMA tag + VIF DIRECT(HL)
                lo2,_=struct.unpack_from('<QQ',d,q)
                if (lo2>>58)&3!=2 or not lo2&0x7fff: break
                k2=lo2&0x7fff; pd+=d[q+16:q+16+min(n-len(pd),k2*16)]; q+=16+k2*16
            uploads.append((trx,pd)); trx=None; continue
        q+=16
    return {'desc':desc,'uploads':uploads}
def decode_ps2(tex):
    ups=tex['uploads']; img=None
    if len(ups)==1:   # MATFIX: direct-colour texture (no CLUT upload; 17 small 8x8 ones in LSW1 scenes). It used to
        (w,h),pd=ups[0]   # become a grey placeholder; re-palettise it (exact while it has <= 256 colours).
        # PSMCT32 (4 bytes a texel), PSMCT24 (3: r g b, alpha 0x80) or PSMCT16 (2: 5-5-5 + alpha bit). The PSMCT24 ones
        # (16 flat 8x8 textures, e.g. Rescue_C's vent panels #98, and real-colour ones in .ghg models) were read as
        # 32-bit: 256 bytes of a 192-byte transfer, the last two rows from the DMA trailer (a dark smeared strip).
        if w*h==0 or (w,h)!=(struct.unpack_from('<H',tex['desc'],0)[0],struct.unpack_from('<I',tex['desc'],4)[0]): return None
        if len(pd)==w*h*4: px=[_rgba_from_ps2(pd[i*4:i*4+4]) for i in range(w*h)]
        elif len(pd)==w*h*3: px=[_rgba_from_ps2(tuple(pd[i*3:i*3+3])+(0x80,)) for i in range(w*h)]
        elif len(pd)==w*h*2:
            px=[]
            for i in range(w*h):
                v=pd[2*i]|pd[2*i+1]<<8
                px.append(_rgba_from_ps2(((v&31)<<3,(v>>5&31)<<3,(v>>10&31)<<3,0x80 if v&0x8000 else 0)))
        else: return None
        pal=sorted(set(px))
        sh=0
        while len(pal)>256 and sh<4:   # more colours than a palette holds (Dogfight_A's 8x128 atmosphere ramp, 327, #131):
            sh+=1; grp={}                # drop low bits per channel until it fits, each texel taking its group's mean
            for c in px: grp.setdefault(tuple(v>>sh for v in c),[]).append(c)
            mean={k:tuple((sum(c[j] for c in g)+len(g)//2)//len(g) for j in range(4)) for k,g in grp.items()}
            px=[mean[tuple(v>>sh for v in c)] for c in px]; pal=sorted(set(px))
        if len(pal)>256: return None
        bpp=4 if len(pal)<=16 else 8; ix={c:k for k,c in enumerate(pal)}
        return {'w':w,'h':h,'bpp':bpp,'idx':[ix[c] for c in px],'clut':pal}
    if len(ups)<2: return None
    (cw,ch),cd=ups[0]; (w,h),pd=ups[1]
    ncol=cw*ch; clut=[_rgba_from_ps2(cd[i*4:i*4+4]) for i in range(ncol)]
    if ncol==256: clut=[clut[_csm1(i)] for i in range(256)]
    bpp=len(pd)*8//(w*h)
    if bpp==4: idx=[(pd[i>>1]>>(4*(i&1)))&15 for i in range(w*h)]
    elif bpp==8: idx=list(pd[:w*h])
    else: return None
    return {'w':w,'h':h,'bpp':bpp,'idx':idx,'clut':clut}
_last=[None,None]
def _decode_all(ps2chunk):
    """decode_ps2 of every texture (a scene asks three times in a row: the last answer is kept; callers do not change it)"""
    if _last[0]!=ps2chunk: _last[:]=[bytes(ps2chunk),[decode_ps2(g) for g in parse_ps2(ps2chunk)[0]]]
    return _last[1]
def texel_alphas(ps2chunk):
    """MATFIX: per PS2 texture, {texel alpha on the PS2 scale (0x80 = 1.0): pixel count} over the pixels actually
    stored (palette entries no pixel uses are ignored). None for a texture that does not decode."""
    out=[]
    for d in _decode_all(ps2chunk):
        if d is None: out.append(None); continue
        h={}
        for k,n in Counter(d['idx']).items():
            a=d['clut'][k][3]; a=0x80 if a>=255 else a//2   # undo _rgba_from_ps2's min(255, a*2)
            h[a]=h.get(a,0)+n
        out.append(h)
    return out
def parse_psp(chunk, base=0):
    n=struct.unpack_from('<I',chunk,base+8)[0]; out=[]
    for i in range(n):
        ra=base+12+i*40; r=struct.unpack_from('<10I',chunk,ra)
        tf,bpp,cf,_,w,h,mips=r[:7]
        hdr=ra+28+r[7]; clut=ra+36+r[9]
        if tf not in (4,5): out.append({'w':w,'h':h,'bpp':None,'tfmt':tf,'rec':r,'hdr':hdr,'clutabs':clut,'chunk':chunk}); continue
        stride=max(16,w*bpp//8); px=hdr+16
        ncol=16 if bpp==4 else 256
        cl=[tuple(chunk[clut+j*4:clut+j*4+4]) for j in range(ncol)]
        idx=[]
        for y in range(h):
            row=chunk[px+y*stride:px+y*stride+stride]
            for x in range(w): idx.append(((row[x>>1]>>(4*(x&1)))&15) if bpp==4 else row[x])
        out.append({'w':w,'h':h,'bpp':bpp,'idx':idx,'clut':cl,'rec':r,'stride':stride,'hdr':hdr})
    # attach raw byte spans (hdr .. next hdr) so unsupported formats can be passed through
    hdrs=sorted(o['hdr'] for o in out if 'hdr' in o)
    for o in out:
        if 'chunk' in o:
            nxt=[h for h in hdrs if h>o['hdr']]; end=nxt[0] if nxt else len(chunk)
            o['raw']=chunk[o['hdr']:end]; o['clutoff']=o['clutabs']-o['hdr']; del o['chunk']
    return out
def to_png(t,path):
    from PIL import Image
    im=Image.new('RGBA',(t['w'],t['h'])); im.putdata([tuple(t['clut'][i]) for i in t['idx']]); im.save(path)

def swizzle(data, stride, h):
    """PSP GE texture swizzle: 16-byte x 8-row blocks stored contiguously, row-major block order."""
    out = bytearray(); bw = stride // 16
    for by in range(0, h, 8):
        for bx in range(bw):
            for r in range(8):
                y = by + r
                out += data[y*stride+bx*16:y*stride+bx*16+16] if y < h else bytes(16)
    return bytes(out)

def clut4_if_few(t):
    """An 8-bit texture whose pixels use 16 or fewer distinct colours (RGBA) is stored as CLUT4 with exactly those
    colours: the GE looks the palette up per texel before filtering, so every texel and every filtered pixel is the
    same, at half the pixel data and a 64-byte instead of 1 KB palette (issue #75). TST0_CLUT4=0 keeps CLUT8."""
    import os
    if t.get('bpp')!=8 or os.environ.get('TST0_CLUT4','1')!='1': return t
    cl=t['clut']; new={}; idx=[]
    for k in t['idx']:
        c=tuple(cl[k]) if k<len(cl) else (0,0,0,0)
        if c not in new:
            if len(new)==16: return t
            new[c]=len(new)
        idx.append(new[c])
    return dict(t,bpp=4,idx=idx,clut=list(new))

def encode_psp(texs, file_off=0, swz=False):
    """texs: list of dict(w,h,bpp(4/8),idx,clut[rgba]). Returns TST0 chunk bytes (mip count 1).
    file_off: absolute offset of the chunk in the file (data is 16-aligned in file coords)."""
    n=len(texs); out=bytearray(12+n*40)
    texs=[clut4_if_few(t) for t in texs]
    for i,t in enumerate(texs):
        pos=len(out); pad=(-(file_off+pos))%16; out+=b'\x00'*pad
        hdr=len(out); w,h,bpp=t['w'],t['h'],t['bpp']; ra=12+i*40
        if bpp is None:  # passthrough of an unsupported (direct-colour) texture
            out+=t['raw']; r=list(t['rec'])
            r[7]=hdr-(ra+28); r[8]=hdr-(ra+32); r[9]=hdr+t['clutoff']-(ra+36)
            r=[x if i<7 else (x if x<2**31 else x-2**32) for i,x in enumerate(r)]; struct.pack_into('<7I3i',out,ra,*r); continue
        stride=max(16,w*bpp//8)
        out+=struct.pack('<I',16)+b'\x00'*12
        pix=bytearray()
        for y in range(h):
            row=bytearray(stride); r=t['idx'][y*w:(y+1)*w]
            if bpp==4:
                for x in range(0,w,2): row[x>>1]=(r[x]&15)|((r[x+1]&15)<<4 if x+1<w else 0)
            else: row[:w]=bytes(r)
            pix+=row
        out+=swizzle(pix,stride,h) if (swz and h%8==0) else pix
        clut=len(out); ncol=16 if bpp==4 else 256
        cl=list(t['clut'])+[(0,0,0,0)]*(ncol-len(t['clut']))
        for c in cl[:ncol]: out+=bytes(c)
        ra=12+i*40
        struct.pack_into('<10I',out,ra,4 if bpp==4 else 5,bpp,3,1,w,h,1,hdr-(ra+28),hdr-(ra+32),clut-(ra+36))
    out+=b'\x00'*((-(file_off+len(out)))%16)
    struct.pack_into('<4sII',out,0,b'TST0',len(out),n)
    return bytes(out)

def downscale(t, f):
    """Point-sample a palettized texture down by integer factor f (keeps palette exact)."""
    if f<=1: return t
    w,h=max(1,t['w']//f),max(1,t['h']//f)
    idx=[t['idx'][(y*f)*t['w']+x*f] for y in range(h) for x in range(w)]
    return dict(t,w=w,h=h,idx=idx)

def pick_factor(w,h,budget=64*64):
    f=1
    while (w//f)*(h//f)>budget and min(w//f,h//f)>8: f*=2
    return f

def convert_ps2_to_psp(ps2chunk, file_off=0, dims=None, budget=64*64, factor=None):
    """PS2 TST0 -> PSP TST0. dims: optional list of (w,h) targets (e.g. from a real PSP file).
    factor: optional {texture index: downscale factor} overriding the budget (1 = full PS2 size)."""
    out=[]
    for i,d in enumerate(_decode_all(ps2chunk)):
        if d is None: d={'w':8,'h':8,'bpp':4,'idx':[0]*64,'clut':[(128,128,128,255)]*16}
        # A texture whose alpha is 0 on every used pixel is a colour-only texture: the PS2 ignores its alpha (draws
        # it with the vertex alpha). Converted as-is it was fully transparent on PSP (e.g. Negotiations A's green
        # table-glow strips vanished). Opt-in (GEN_ZERO_ALPHA=opaque): no visible change in the Negotiations A test, 2026-12-07.
        elif os.environ.get('GEN_ZERO_ALPHA', 'keep') == 'opaque' and all(d['clut'][k][3] == 0 for k in set(d['idx'])):
            d=dict(d, clut=[(c[0],c[1],c[2],255) for c in d['clut']])
        if factor and i in factor: f=factor[i]
        elif dims: f=max(1,d['w']//dims[i][0])
        else: f=pick_factor(d['w'],d['h'],budget)
        out.append(downscale(d,f))
    return encode_psp(out,file_off,swz=True)   # the engine draws scene textures in swizzled mode (as characters)
