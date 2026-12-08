"""Walk a PS2 DMA source chain inside a file (TT character meshes). Yields (kind, tag_off, info, vif_bytes)."""
import struct,sys,os
sys.path.insert(0,os.path.dirname(__file__)); import vif
def walk(b,start,limit=200000,callbase=None):
    p=start; n=0; stack=[]; cb=start if callbase is None else callbase
    while n<limit:
        lo,hi=struct.unpack_from('<II',b,p); qwc=lo&0xffff; tid=(lo>>28)&7; addr=hi&0x7fffffff
        vifw=b[p+8:p+16]
        if tid==1:   # cnt: data follows tag
            yield 'cnt',p,dict(qwc=qwc),vifw+b[p+16:p+16+qwc*16]; p+=16+qwc*16
        elif tid==3 or tid==4: # ref / refs: data at addr
            yield 'ref',p,dict(qwc=qwc,addr=addr),vifw
            p+=16
        elif tid==0: # refe: ref then end
            yield 'refe',p,dict(qwc=qwc,addr=addr),vifw; return
        elif tid==5: # call: data follows, continue at addr, return after data
            yield 'call',p,dict(qwc=qwc,addr=addr),vifw+b[p+16:p+16+qwc*16]
            stack.append(p+16+qwc*16); p=cb+addr
        elif tid==6: # ret
            yield 'ret',p,dict(qwc=qwc),vifw+b[p+16:p+16+qwc*16]
            if not stack: return
            p=stack.pop()
        elif tid==7: # end
            yield 'end',p,dict(qwc=qwc),vifw+b[p+16:p+16+qwc*16]; return
        elif tid==2: # next
            yield 'next',p,dict(qwc=qwc,addr=addr),vifw+b[p+16:p+16+qwc*16]; p=addr
        else:
            yield '?',p,dict(lo=hex(lo)),b''; return
        n+=1
