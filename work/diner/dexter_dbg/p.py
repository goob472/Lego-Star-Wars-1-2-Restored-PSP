import struct,sys
D='../build/diner/files/levels/episode_iv/ending/episode4ending_a/ai/episode4ending_a.ai2'
d=open(D,'rb').read()
i=d.find(b'Dexter\0'); print('Dexter at',hex(i),'count before:',struct.unpack_from('<I',d,i-4))
class R:
    def __init__(s,d,o): s.d=d;s.o=o
    def u32(s): v=struct.unpack_from('<I',s.d,s.o)[0]; s.o+=4; return v
    def f(s): v=struct.unpack_from('<f',s.d,s.o)[0]; s.o+=4; return v
    def u16(s): v=struct.unpack_from('<H',s.d,s.o)[0]; s.o+=2; return v
    def u8(s): v=s.d[s.o]; s.o+=1; return v
    def b(s,n): v=s.d[s.o:s.o+n]; s.o+=n; return v
def rec(r,ver=14):
    x={}
    x['name']=r.b(16).split(b'\0')[0]; x['script']=r.b(16).split(b'\0')[0]
    c=r.b(0x20 if ver>=14 else 0x10); x['char']=c[:16].split(b'\0')[0]; x['char2']=c[16:].split(b'\0')[0]
    x['pos']=(r.f(),r.f(),r.f()); x['rot']=struct.unpack('<h',struct.pack('<H',r.u16()))[0]
    x['n50']=r.u8(); x['b51']=r.u8(); x['m58']=r.u32(); x['f5c']=r.f(); x['f60']=r.f(); x['u48']=r.u32()
    x['tbl']=r.u8(); x['b38']=r.u8(); x['u16_34']=r.u16()
    x['f64']=[r.f() for _ in range(4)]
    x['pathflag']=r.u32()
    if x['pathflag']: x['path']=r.b(16)
    x['locflag']=r.u32()
    if x['locflag']: x['loc']=r.b(16)
    x['b84']=[r.u8() for _ in range(4)]; x['f88']=r.f(); x['f8c']=r.f(); x['f90']=r.f()
    if 0<x['b84'][3]<2: x['path74']=r.b(16)
    x['f94']=[r.f() for _ in range(4)]; x['skip']=r.u32()
    return x
r=R(d,i)
for k in range(2):
    s=r.o; x=rec(r); print(k,hex(s),'size',hex(r.o-s)); 
    for a,b in x.items(): print('   ',a,b)
print('next u32 (seat count?)',r.u32(), 'remaining',len(d)-r.o)
