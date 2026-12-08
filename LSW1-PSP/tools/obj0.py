"""Robust walker for PS2 OBJ0 (LSW1 + LSW2). A record = header (variable length) + u32 packetSize +
DMA packet (starts with a DMA tag 0x?005xxxx) + 0x20 trailer."""
import struct
def find_packet(o,p):
    q=p+0x20
    while q+8<=len(o) and q<p+0x400:
        w=struct.unpack_from('<I',o,q)[0]
        if (w>>16)&0xff==0x05 and (w>>28) in (1,2,3,6) and (w&0xffff):
            size=struct.unpack_from('<I',o,q-4)[0]
            if size%16==0 and 0<size<=len(o)-q: return q,size
        q+=4
    return None,None
def walk(o):
    p=0x10; recs=[]
    while p<len(o)-0x20:
        pk,size=find_packet(o,p)
        if pk is None: return recs,False,p
        recs.append(dict(hdr=p,pk=pk,size=size,hdrwords=struct.unpack_from(f'<{(pk-4-p)//4}I',o,p),trailer=struct.unpack_from('<8I',o,pk+size)))
        p=pk+size+0x20
    return recs,p==len(o),p
