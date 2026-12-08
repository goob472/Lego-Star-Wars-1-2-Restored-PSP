import sys,struct; sys.path.insert(0,'tools/harness')
from fast import Fast
f=Fast.attach(45001)
b=f.read(0x36e880,0x408)
open('work/harness/_blk0.bin','wb').write(b)
for i in range(32):
    flg=f.read(0x2523dc+0x70*i+0x2e,1)[0]
    rec=b[0x1a0+12*i:0x1a0+12*i+12]
    par=struct.unpack('<H',f.read(0x2523dc+0x70*i+0x38,2))[0]
    print(i,hex(flg),rec[:8].hex(),struct.unpack('<f',rec[8:])[0],par)
print(b[0x3c0:0x3d0].hex(), 'ebd0:',b[0x350:0x370].hex())
print('ec40',b[0x3c0:0x3d0].hex(), 'ec00',b[0x380:0x3c0].hex())
print('ebac',[b[0x32c+16*i] for i in range(3)])
print("total",f.read_u32(0x25c2e0), f.read_u32(0x25c2e0-0), "9a78", f.read_u32(0x262868-0x6588 if False else 0x25a878))
