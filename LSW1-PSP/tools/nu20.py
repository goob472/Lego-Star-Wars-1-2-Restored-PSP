"""Walk the chunk list of a TT 'NU20' scene file (.gsc PS2 / .psc PSP)."""
import struct,sys
def chunks(b):
    assert b[:4]==b'NU20'; out=[]; p=16
    while p+8<=len(b):
        tag=b[p:p+4]; sz=struct.unpack_from('<I',b,p+4)[0]
        if not tag.isalnum() or sz<8: break
        out.append((tag.decode(),p,sz)); p+=sz
    return out,p
if __name__=='__main__':
    for f in sys.argv[1:]:
        b=open(f,'rb').read(); c,end=chunks(b)
        print(f.split('/')[-1],len(b),'parsed to',end, ' '.join(f'{t}:{s}' for t,_,s in c))

def replace_chunk(b, tag, newchunk):
    """Return file bytes with chunk `tag` replaced; fixes the NU20 header's (negative) size."""
    import struct
    c,end=chunks(b); t=[x for x in c if x[0]==tag][0]; _,p,s=t
    nb=bytearray(b[:p]+newchunk+b[p+s:])
    struct.pack_into('<i',nb,4,-len(nb))
    return bytes(nb)

def remove_chunk(b, tag):
    import struct
    c,end=chunks(b); t=[x for x in c if x[0]==tag]
    if not t: return b
    _,p,s=t[0]; nb=bytearray(b[:p]+b[p+s:]); struct.pack_into('<i',nb,4,-len(nb)); return bytes(nb)
