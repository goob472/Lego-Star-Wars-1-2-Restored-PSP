"""MS00 (materials): PS2 464-byte records -> PSP 724-byte records.
PS2 bytes 0x158..0x1d0 map to PSP 0x25c..0x2d4 (the rest is runtime scratch, zero in files).
Fixes: field 0x168 (PSP 0x26c) is an index: 0 -> -1, n -> n-1; neutral PS2 colour 0.5,0.5,0.5 -> 1,1,1."""
import struct
PS2,PSP=464,724
def convert(chunk, file_off=0):
    n=struct.unpack_from('<I',chunk,8)[0]
    out=bytearray(chunk[:16])
    for i in range(n):
        g=chunk[16+i*PS2:16+(i+1)*PS2]; m=bytearray(PSP)
        m[0x25c:0x2d4]=g[0x158:0x1d0]
        v=struct.unpack_from('<I',g,0x168)[0]; struct.pack_into('<i',m,0x26c,-1 if v==0 else v-1)
        c=struct.unpack_from('<3f',g,0x180)
        if all(abs(x-0.5)<1e-6 for x in c): struct.pack_into('<3f',m,0x284,1.0,1.0,1.0)
        import os
        if os.environ.get('MS_UNTEX_A') and struct.unpack_from('<i',g,0x1a4)[0]<0:
            struct.pack_into('<f',m,0x290,float(os.environ['MS_UNTEX_A']))
        if os.environ.get('MS_UNTEX_FLAG') and struct.unpack_from('<i',g,0x1a4)[0]<0:
            m[0x270]&=~int(os.environ['MS_UNTEX_FLAG'],0)&0xff
        out+=m
    out+=bytes((-(file_off+len(out)))%16)
    struct.pack_into('<I',out,4,len(out))
    return bytes(out)
