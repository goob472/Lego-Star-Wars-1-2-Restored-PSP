#!/usr/bin/env python3
"""LSW2 reads audio\\music.txt (0x15cb44) into three lists on its stack: 512 streams (two per track), 32 quiet/action
pairs, 128 ambience pairs. With LSW1's music and cutscene tracks there are 536 streams and 39 pairs: the last streams ran
over the first pairs. The lists get room for 576 streams and 48 pairs, the function's stack frame grows with them.
  post_musiclist.py BOOT EBOOT"""
import struct, sys
F, END, FRAME = 0x15cb44, 0x15d14c, 0x3890
STREAMS, PAIRS = (576 - 512) * 0x14, (48 - 32) * 0x1c
P_AT, A_AT = 0x2820, 0x3624                     # first byte after the streams; ambience pairs (after the pairs)


def move(imm): return imm + (STREAMS if imm >= P_AT else 0) + (PAIRS if imm >= A_AT else 0)


for path in sys.argv[1:]:
    b = bytearray(open(path, 'rb').read()); n = 0
    if struct.unpack_from('<I', b, F + 0x74)[0] != 0x27bd0000 | (-FRAME & 0xffff): sys.exit('%s: 0x15cb44 is not as expected' % path)
    for a in range(F, END, 4):
        w = struct.unpack_from('<I', b, a + 0x74)[0]; op, rs, rt, imm = w >> 26, w >> 21 & 31, w >> 16 & 31, w & 0xffff
        if rs != 29 or not (op in (8, 9) or op >= 32): continue
        new = (-move(FRAME)) & 0xffff if rt == 29 and imm >= 0x8000 else move(imm)
        if new != imm: struct.pack_into('<I', b, a + 0x74, w & 0xffff0000 | new); n += 1
    open(path, 'wb').write(b); print('music list: %d stack offsets moved in %s' % (n, path))
