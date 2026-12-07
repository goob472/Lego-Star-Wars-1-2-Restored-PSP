#!/usr/bin/env python
"""Tiny Allegrex/MIPS32 little-endian disassembler + encoder helpers (subset).
Used by inject.py for hook verification. Unknown opcodes print as .word.
"""
import struct

REG = ['zero', 'at', 'v0', 'v1', 'a0', 'a1', 'a2', 'a3', 't0', 't1', 't2', 't3', 't4', 't5', 't6', 't7',
       's0', 's1', 's2', 's3', 's4', 's5', 's6', 's7', 't8', 't9', 'k0', 'k1', 'gp', 'sp', 'fp', 'ra']
R = {n: i for i, n in enumerate(REG)}


def s16(x):
    return x - 0x10000 if x & 0x8000 else x


def dis(w, pc):
    op = w >> 26
    rs, rt, rd, sa, fn = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31, (w >> 6) & 31, w & 63
    imm = w & 0xffff
    r = lambda i: '$' + REG[i]
    if w == 0:
        return 'nop'
    if op == 0:
        rr = {0x21: 'addu', 0x23: 'subu', 0x24: 'and', 0x25: 'or', 0x26: 'xor', 0x27: 'nor', 0x2a: 'slt', 0x2b: 'sltu',
              0x20: 'add', 0x22: 'sub', 0x2c: 'max', 0x2d: 'min', 0x0a: 'movz', 0x0b: 'movn'}
        if fn in rr:
            return '%s %s, %s, %s' % (rr[fn], r(rd), r(rs), r(rt))
        if fn in (0, 2, 3):
            return '%s %s, %s, %d' % ({0: 'sll', 2: 'srl', 3: 'sra'}[fn], r(rd), r(rt), sa)
        if fn in (4, 6, 7):
            return '%s %s, %s, %s' % ({4: 'sllv', 6: 'srlv', 7: 'srav'}[fn], r(rd), r(rt), r(rs))
        if fn == 8:
            return 'jr %s' % r(rs)
        if fn == 9:
            return 'jalr %s, %s' % (r(rd), r(rs))
        if fn == 0x0c:
            return 'syscall 0x%x' % ((w >> 6) & 0xfffff)
        if fn in (0x10, 0x12):
            return '%s %s' % ('mfhi' if fn == 0x10 else 'mflo', r(rd))
        if fn in (0x11, 0x13):
            return '%s %s' % ('mthi' if fn == 0x11 else 'mtlo', r(rs))
        if fn in (0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d):
            return '%s %s, %s' % ({0x18: 'mult', 0x19: 'multu', 0x1a: 'div', 0x1b: 'divu', 0x1c: 'madd', 0x1d: 'maddu'}[fn], r(rs), r(rt))
        if fn in (0x2e, 0x2f):
            return '%s %s, %s' % ('msub' if fn == 0x2e else 'msubu', r(rs), r(rt))
    if op == 1:
        n = {0: 'bltz', 1: 'bgez', 2: 'bltzl', 3: 'bgezl', 16: 'bltzal', 17: 'bgezal'}.get(rt)
        if n:
            return '%s %s, 0x%x' % (n, r(rs), pc + 4 + (s16(imm) << 2))
    if op == 2 or op == 3:
        return '%s 0x%x' % ('j' if op == 2 else 'jal', (w & 0x3ffffff) << 2 | ((pc + 4) & 0xf0000000))
    if op in (4, 5, 0x14, 0x15):
        n = {4: 'beq', 5: 'bne', 0x14: 'beql', 0x15: 'bnel'}[op]
        return '%s %s, %s, 0x%x' % (n, r(rs), r(rt), pc + 4 + (s16(imm) << 2))
    if op in (6, 7, 0x16, 0x17):
        n = {6: 'blez', 7: 'bgtz', 0x16: 'blezl', 0x17: 'bgtzl'}[op]
        return '%s %s, 0x%x' % (n, r(rs), pc + 4 + (s16(imm) << 2))
    if op in (8, 9, 0xa, 0xb):
        return '%s %s, %s, %d' % ({8: 'addi', 9: 'addiu', 0xa: 'slti', 0xb: 'sltiu'}[op], r(rt), r(rs), s16(imm))
    if op in (0xc, 0xd, 0xe):
        return '%s %s, %s, 0x%x' % ({0xc: 'andi', 0xd: 'ori', 0xe: 'xori'}[op], r(rt), r(rs), imm)
    if op == 0xf:
        return 'lui %s, 0x%x' % (r(rt), imm)
    mem = {0x20: 'lb', 0x21: 'lh', 0x22: 'lwl', 0x23: 'lw', 0x24: 'lbu', 0x25: 'lhu', 0x26: 'lwr', 0x28: 'sb', 0x29: 'sh',
           0x2a: 'swl', 0x2b: 'sw', 0x2e: 'swr', 0x2f: 'cache', 0x30: 'll', 0x31: 'lwc1', 0x38: 'sc', 0x39: 'swc1'}
    if op in mem:
        return '%s %s, %d(%s)' % (mem[op], r(rt) if op not in (0x31, 0x39) else '$f%d' % rt, s16(imm), r(rs))
    if op == 0x11:  # COP1 (single precision only on Allegrex)
        fs, ft, fd = rd, rt, sa
        if rs in (0, 2, 4, 6):
            return '%s %s, $f%d' % ({0: 'mfc1', 2: 'cfc1', 4: 'mtc1', 6: 'ctc1'}[rs], r(rt), fs)
        if rs == 8 and rt < 4:
            return '%s 0x%x' % (['bc1f', 'bc1t', 'bc1fl', 'bc1tl'][rt], pc + 4 + (s16(imm) << 2))
        if rs == 16:
            f3 = {0: 'add.s', 1: 'sub.s', 2: 'mul.s', 3: 'div.s'}
            f2 = {4: 'sqrt.s', 5: 'abs.s', 6: 'mov.s', 7: 'neg.s', 12: 'round.w.s', 13: 'trunc.w.s', 14: 'ceil.w.s', 15: 'floor.w.s', 36: 'cvt.w.s'}
            if fn in f3: return '%s $f%d, $f%d, $f%d' % (f3[fn], fd, fs, ft)
            if fn in f2: return '%s $f%d, $f%d' % (f2[fn], fd, fs)
            if fn >= 48:
                c = ['f', 'un', 'eq', 'ueq', 'olt', 'ult', 'ole', 'ule', 'sf', 'ngle', 'seq', 'ngl', 'lt', 'nge', 'le', 'ngt'][fn & 15]
                return 'c.%s.s $f%d, $f%d' % (c, fs, ft)
        if rs == 20 and fn == 0x20:
            return 'cvt.s.w $f%d, $f%d' % (fd, fs)
        if rs == 17:
            return '.word 0x%08x   ; DOUBLE-PRECISION FPU (illegal on Allegrex)' % w
    if op == 0 and fn == 0x0f:
        return 'sync'
    if op == 0x1f:  # SPECIAL3
        if fn == 0 : return 'ext %s, %s, %d, %d' % (r(rt), r(rs), sa, rd + 1)
        if fn == 4 : return 'ins %s, %s, %d, %d' % (r(rt), r(rs), sa, rd - sa + 1)
        if fn == 0x20:
            n = {0x10: 'seb', 0x18: 'seh', 0x02: 'wsbh', 0x0: 'bitrev?'}.get(sa)
            if n: return '%s %s, %s' % (n, r(rd), r(rt))
    if op == 0x1c:  # Allegrex SPECIAL2
        n = {0x16: 'clz', 0x17: 'clo'}.get(fn)
        if n: return '%s %s, %s' % (n, r(rd), r(rs))
    return '.word 0x%08x' % w


def dis_range(data, base, off, n):
    out = []
    for i in range(n):
        w = struct.unpack_from('<I', data, off + 4 * i)[0]
        out.append('%08x: %08x  %s' % (base + 4 * i, w, dis(w, base + 4 * i)))
    return out


# --- encoders -------------------------------------------------------------
def I(op, rs, rt, imm):
    return (op << 26) | (rs << 21) | (rt << 16) | (imm & 0xffff)

def addiu(rt, rs, imm): return I(9, rs, rt, imm)
def lw(rt, off, rs): return I(0x23, rs, rt, off)
def sw(rt, off, rs): return I(0x2b, rs, rt, off)
def j(target): return (2 << 26) | ((target >> 2) & 0x3ffffff)
def jal(target): return (3 << 26) | ((target >> 2) & 0x3ffffff)
def swc1(ft, off, rs): return I(0x39, rs, ft, off)
def lwc1(ft, off, rs): return I(0x31, rs, ft, off)
def cfc1(rt, fs): return (0x11 << 26) | (2 << 21) | (rt << 16) | (fs << 11)
def ctc1(rt, fs): return (0x11 << 26) | (6 << 21) | (rt << 16) | (fs << 11)
def mfhi(rd): return (rd << 11) | 0x10
def mflo(rd): return (rd << 11) | 0x12
def mthi(rs): return (rs << 21) | 0x11
def mtlo(rs): return (rs << 21) | 0x13
NOP = 0


def is_branch_or_jump(w):
    op = w >> 26
    if op in (1, 2, 3, 4, 5, 6, 7, 0x14, 0x15, 0x16, 0x17):
        return True
    if op == 0x11 and ((w >> 21) & 31) == 8:  # bc1
        return True
    if op == 0x10 and ((w >> 21) & 31) == 8:
        return True
    if op == 0 and (w & 0x3f) in (8, 9):
        return True
    return False


def branch_target(w, pc):
    """Static target of pc-relative branch / j / jal at pc, or None."""
    op = w >> 26
    if op in (2, 3):
        return ((w & 0x3ffffff) << 2) | ((pc + 4) & 0xf0000000)
    if op in (1, 4, 5, 6, 7, 0x14, 0x15, 0x16, 0x17) or (op in (0x10, 0x11) and ((w >> 21) & 31) == 8):
        return pc + 4 + (s16(w & 0xffff) << 2)
    return None
