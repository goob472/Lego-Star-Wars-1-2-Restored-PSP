"""PSP DISP parser built from the engine loader (BOOT.BIN 0x30970/0x30ea4)."""
import struct,sys,os
sys.path.insert(0,os.path.dirname(__file__))
from nu20 import chunks
def rel(d,p):
    v=struct.unpack_from('<i',d,p)[0]; return p+v if v else None
def records(d):
    """master render list: 8-byte records {u8 type, ., u8 hi, ., u24 lo, u8 gecmd} relative to record; ends with type 0x8e"""
    s0=8; p=s0+8+struct.unpack_from('<I',d,s0+8)[0]; out=[]
    while True:
        t=d[p]; v=(d[p+2]<<24)|(d[p+6]<<16)|(d[p+5]<<8)|d[p+4]
        if v>=0x80000000: v-=1<<32
        out.append(dict(at=p,type=t,tgt=(p+v) if v else None,cmd=d[p+7]))
        if t==0x8e: return out
        p+=8
def load(psc):
    b=open(psc,'rb').read(); c,_=chunks(b); cm={t:(p,s) for t,p,s in c}
    dp,ds=cm['DISP']; return b,cm,dp,b[dp:dp+ds]

def mesh_origins(d):
    R=records(d); ms=[]
    for r in R:
        if r['type']==0x82 and r['tgt'] not in ms: ms.append(r['tgt'])
    return ms
def decode_mesh(d,m):
    """returns dict(hdr_start, vstart, list words, strips[(prim, [verts])], texscale)"""
    size=struct.unpack_from('<I',d,m)[0]&0xffffff; s1=m-size
    j=m+4; base=0; strips=[]; ts=[None]*4; vt=None; va=None; words=[]
    while True:
        x=struct.unpack_from('<I',d,j)[0]; words.append(x); j+=4; c=x>>24; a=x&0xffffff
        if 0x48<=c<=0x4b: ts[c-0x48]=struct.unpack('<f',struct.pack('<I',a<<8))[0]
        elif c==0x12: vt=a
        elif c==0x01: va=m+((a-(1<<24)) if a&0x800000 else a)
        elif c==0x04:
            n=a&0xffff; prim=(a>>16)&7; vs=[]
            vsz,F=vlayout(vt)
            for k in range(n):
                r=read_vert(d,va+k*vsz,vt); p=r.get('p',(0,0,0))
                uv=r.get('uv',(0,0)); vs.append((p[0],p[1],p[2],uv[0],uv[1],r.get('c',(0,))[0]))
            strips.append((prim,vs)); va+=n*vsz
        elif c==0x0b: break
    return dict(origin=m,hdr=s1,size=size,words=words,strips=strips,texscale=ts,vtype=vt,posf=bool(vt and (vt>>7)&3==3))

def vlayout(vt):
    """PSP GE vertex layout -> (size, fields{name:(offset,fmt,count)})"""
    tc=vt&3; col=(vt>>2)&7; nrm=(vt>>5)&3; pos=(vt>>7)&3; wt=(vt>>9)&3; nw=((vt>>14)&7)+1
    sz={1:1,2:2,3:4}; off=0; al=1; F={}
    def add(name,bytes_,cnt,fmt):
        nonlocal off,al
        off=(off+bytes_-1)//bytes_*bytes_; F[name]=(off,fmt,cnt); off+=bytes_*cnt; al=max(al,bytes_)
    if wt: add('w',sz[wt],nw,{1:'B',2:'H',3:'f'}[wt])
    if tc: add('uv',sz[tc],2,{1:'B',2:'h',3:'f'}[tc])
    if col: add('c',4 if col==7 else 2,1,'I' if col==7 else 'H')
    if nrm: add('n',sz[nrm],3,{1:'b',2:'h',3:'f'}[nrm])
    if pos: add('p',sz[pos],3,{1:'b',2:'h',3:'f'}[pos])
    size=(off+al-1)//al*al
    return size,F
def read_vert(d,a,vt):
    size,F=vlayout(vt); out={}
    for k,(o,fmt,cnt) in F.items(): out[k]=struct.unpack_from('<'+fmt*cnt,d,a+o)
    return out
