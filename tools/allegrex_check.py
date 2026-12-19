#!/usr/bin/env python
"""allegrex_check.py - verify that machine code only uses opcodes the PSP CPU (Allegrex) really implements.

This file is under the GNU General Public License, version 2 or later (tools/licenses/gpl-2.0.txt), because its
tables are derived from PPSSPP (Copyright (c) the PPSSPP Project), Core/MIPS/MIPSTables.cpp (tableImmediate / tableSpecial / tableSpecial2 / tableSpecial3 /
tableRegImm / tableCop1*).  Deliberately STRICTER than the hardware: VFPU, COP0/COP2, traps (teq/tne/break, which the
compiler emits for div-by-zero checks), 'mul' (SPECIAL2 0x02 does NOT exist on Allegrex), double-precision FPU (fmt D),
lwc2/swc2, ldc1/sdc1 are all rejected.  Allowed beyond MIPS II: movz/movn/clz/clo/max/min/madd/msub, ext/ins/seb/seh/
wsbh/bitrev, sync, cache, ll/sc.

    check(word) -> None if ok else reason string
    scan(words, base) -> list of (addr, word, reason)
"""
import struct

SPECIAL = {0x00, 0x02, 0x03, 0x04, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0f, 0x10, 0x11, 0x12, 0x13,
           0x16, 0x17, 0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d,
           0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x2f}
REGIMM = {0, 1, 2, 3, 16, 17, 18, 19}
OPS = {0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x0e, 0x0f, 0x14, 0x15, 0x16, 0x17,
       0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x28, 0x29, 0x2a, 0x2b, 0x2e, 0x2f, 0x30, 0x31, 0x38, 0x39}
COP1S = set(range(0, 8)) | {12, 13, 14, 15, 36} | set(range(48, 64))


def check(w):
    op = w >> 26
    rs, rt, fn = (w >> 21) & 31, (w >> 16) & 31, w & 63
    if op == 0:
        if fn in SPECIAL:
            return None
        return 'SPECIAL fn 0x%02x not on Allegrex (or trap/break)' % fn
    if op == 1:
        return None if rt in REGIMM else 'REGIMM rt %d unsupported' % rt
    if op == 0x11:
        if rs in (0, 2, 4, 6):
            return None
        if rs == 8:
            return None if rt < 4 else 'bc1 variant'
        if rs == 16:
            return None if fn in COP1S else 'COP1.S fn 0x%02x unsupported' % fn
        if rs == 20:
            return None if fn == 0x20 else 'COP1.W fn 0x%02x unsupported' % fn
        if rs == 17:
            return 'DOUBLE-precision FPU op (fmt D) - Allegrex FPU is single only'
        return 'COP1 rs %d unsupported' % rs
    if op == 0x1f:
        if fn == 0 or fn == 4:
            return None
        if fn == 0x20 and (w >> 6) & 31 in (2, 3, 0x10, 0x14, 0x18, 0x1c):
            return None
        return 'SPECIAL3 fn 0x%02x sa %d unsupported' % (fn, (w >> 6) & 31)
    if op == 0x1c:
        return 'SPECIAL2 (mul/madd-r2/clz-r1...) not on Allegrex (fn 0x%02x)' % fn
    if op in OPS:
        return None
    if op == 0x35 or op == 0x3d:
        return 'ldc1/sdc1 (double) not supported'
    return 'opcode 0x%02x not supported (VFPU/COP0/COP2/unknown)' % op


def scan(words, base):
    return [(base + 4 * i, w, r) for i, w in enumerate(words) for r in [check(w)] if r]


if __name__ == '__main__':
    import sys
    d = open(sys.argv[1], 'rb').read()
    ws = struct.unpack('<%dI' % (len(d) // 4), d[:len(d) // 4 * 4])
    bad = scan(ws, 0)
    print('%d words, %d unsupported' % (len(ws), len(bad)))
    for a, w, r in bad[:50]:
        print('  %08x %08x %s' % (a, w, r))
