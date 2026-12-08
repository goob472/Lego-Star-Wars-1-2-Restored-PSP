import sys,struct; sys.path.insert(0,'tools/harness')
from fast import Fast
port=int(sys.argv[1]) if len(sys.argv)>1 else 45001
f=Fast.attach(port)
B=0x36e880
b=bytearray(f.read(B,0x408))
def W(addr,data): b[addr-B:addr-B+len(data)]=data
# chapters
for i in range(32):
    flg=f.read(0x2523dc+0x70*i+0x2e,1)[0]
    r=0x36ea20+12*i
    if i in (27,28,29,30,31) or True:
        for k in range(8): b[r-B+k]=1
    b[r-B+5]=10
    par=struct.unpack('<H',f.read(0x2523dc+0x70*i+0x38,2))[0]
    W(r+8,struct.pack('<f',1.0))   # best time below par
# per-level collected masks
for lv in range(0,194):
    W(0x36e892+2*lv,struct.pack('<H',0xffff))
# char bitfields: bits 0..239 both
for base in (0x36ec00,0x36ec20):
    W(base,b'\xff'*30)
W(0x36ec1e,struct.pack('<H',0x03ff)) if False else None
b[0x36ec1e-B:0x36ec20-B]=struct.pack('<H',0x03ff)
b[0x36ec3e-B:0x36ec40-B]=b'\0\0'
W(0x36ec40,struct.pack('<I',0x1ffffff))
W(0x36ec44,struct.pack('<Q',(1<<61)-1))
W(0x36ebd0,b'\xff'*8)
for i in range(3): b[0x36ebac-B+16*i]=1
f.write(B,bytes(b))
print("written")
