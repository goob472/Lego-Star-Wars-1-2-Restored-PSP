r"""Fixed character numbers in LSW2's code, for LSW1's own character entries (the Free Play copies, ids 304..).

LSW2 ties some behaviour to a character's number (halfword +0xf22): Grievous' and the bodyguards' moves, Jar Jar's jump,
Maul's double blade, the Wookiees, Yoda, R2-D2 ... A copy has another number and would miss all of it. The character
record is 0xf68 bytes with four unused bytes at its end; src/lsw1_baseid.c keeps "the number this character behaves as"
in the halfword +0xf64 whenever the number is set. This tool finds every load of +0xf22 whose value is ONLY compared with
constants (followed along all paths until it is overwritten) and writes into the built files that the load reads +0xf64
instead: nothing is added to the per-frame cost. Loads that are also used as a number (table index, argument, compared with
another character's number) are left alone and listed, except the five in RELOAD, which fetch the real number again.

  python post_baseid.py BOOT.BIN EBOOT.BIN      (the built files; patched in place)"""
import json, os, struct, sys

F_ID, F_BASE, CODE_END = 0xf22, 0xf64, 0x20e000
# compared with a constant that is set on another path (read by hand)
CONST_OK = {(0x1374dc, 0x137508), (0x159e28, 0x159e68), (0x159dcc, 0x159dd0), (0x159dcc, 0x159f40), (0x159d98, 0x159dd0),
            (0x159d98, 0x159f40), (0x159d1c, 0x159dd0), (0x159d1c, 0x159f40), (0x15a0d0, 0x15a120), (0x1862d4, 0x1863d8)}
# range tests, jump tables by number (0xfdbc0: what a hit does to each character) and two functions that take a number
SWITCH = {0x0fc44c, 0x0fdbc0, 0x1342d4, 0x15ef84, 0x16d12c, 0x174b5c, 0x174c38, 0x175bc8, 0x1770a8, 0x177594, 0x178fb4, 0x17fea0,
          0x17feac, 0x17feb8, 0x17fecc, 0x17fee0, 0x17fef4, 0x180b98, 0x1dd708, 0x0f8d10, 0x165110}
# compared with a number loaded before a branch, which const_of (a straight line back) does not see; the load is
# overwritten on every path right after (read by hand, #182): Jar Jar's double jump (94: the jump2 apex at 0x16fe10, jump3
# instead of the lunge at 0x16fed8), Grievous' two-arm jump and jump2 (55: 0x1701d4, 0x1702a8) and Yoda (5, s0 from the
# delay slot at 0x17f294, or 222 his ghost: 1.0 at sp+36 instead of (+0x230 - +0x18c) / +0x1f0, at 0x17fdd4)
BRANCH_CONST = {0x16fe10, 0x16fed8, 0x1701d4, 0x1702a8, 0x17fdd4}
# the number is an argument later on: (load, use) -> the instructions that fetch the real number again
RELOAD = {(0x1646e0, 0x164774): [(0x164700, 4, 18), (0x164744, 4, 18), (0x164760, 4, 18), (0x164768, 4, 18)],   # `lh a1,0xd42(s)` right
          (0x17447c, 0x17453c): [(0x1744cc, 4, 16), (0x174510, 4, 16), (0x174528, 4, 16), (0x174530, 4, 16)],   # after `sh a1`: spare
          (0x166460, 0x1664b4): [(0x1664b4, 4, 17)], (0x1671ac, 0x167200): [(0x167200, 5, 21)],                  # move a,reg
          (0x176750, 0x1767a4): [(0x1767a4, 4, 17)]}                                                             # (addr, reg, char reg)


class Img:
    def __init__(self, p): self.d = open(p, 'rb').read()
    def w(self, v): return struct.unpack_from('<I', self.d, v + 0x74)[0]


def dec(w):
    """(reads, writes) register sets of one instruction, integer registers only"""
    op, rs, rt, rd, fn = w >> 26, w >> 21 & 31, w >> 16 & 31, w >> 11 & 31, w & 63
    if op == 0:
        if fn == 8: return {rs}, set()
        if fn == 9: return {rs}, {rd}
        if fn in (0x18, 0x19, 0x1a, 0x1b, 0x1c, 0x1d, 0x2e, 0x2f): return {rs, rt}, set()
        if fn in (0x10, 0x12): return set(), {rd}
        if fn in (0x11, 0x13): return {rs}, set()
        if fn in (0, 2, 3): return {rt}, {rd}
        if fn in (0xa, 0xb): return {rs, rt, rd}, {rd}
        return {rs, rt}, {rd}
    if op == 1: return {rs}, set()
    if op in (2, 3): return set(), set()
    if op in (4, 5, 0x14, 0x15): return {rs, rt}, set()
    if op in (6, 7, 0x16, 0x17): return {rs}, set()
    if op == 0xf: return set(), {rt}
    if 8 <= op <= 0xe: return {rs}, {rt}
    if op in (0x10, 0x11, 0x12):
        if rs in (0, 2, 3): return set(), {rt}
        if rs in (4, 6, 7): return {rt}, set()
        return set(), set()
    if op == 0x1f: return {rs, rt}, {rt, rd}
    if op == 0x1c: return {rs, rt}, {rd}
    if 0x20 <= op <= 0x26: return {rs}, {rt}
    if 0x28 <= op <= 0x2e: return {rs, rt}, set()
    return {rs}, set()


def is_branch(w): return (w >> 26) in (4, 5, 6, 7, 0x14, 0x15, 0x16, 0x17, 1) or (w >> 26 == 0x11 and w >> 21 & 31 == 8)


def callee_reads(img, f, reg, memo={}):
    """does the function at f read the argument register before writing it?"""
    if (f, reg) not in memo:
        memo[f, reg] = False                     # recursion: assume no
        u = follow(img, f - 4, reg, True)
        memo[f, reg] = u is None or bool(u)
    return memo[f, reg]


def follow(img, start, reg, entry=False):
    """all uses of reg after the load at start: [(addr, word)], or None when a path cannot be followed"""
    uses, seen, todo = {}, set(), []
    prev = img.w(start - 4)
    if entry: todo.append(start + 4)
    elif is_branch(prev) or prev >> 26 in (2, 3) or (prev >> 26 == 0 and prev & 63 in (8, 9)):      # the load sits in a delay slot
        if not is_branch(prev): return None
        off = prev & 0xffff; off -= (off & 0x8000) << 1
        todo.append(start + 4 * off)                      # taken: branch target (start - 4 + 4 + 4 * off)
        always = prev >> 26 == 4 and (prev >> 21 & 31) == (prev >> 16 & 31)
        if prev >> 26 not in (0x14, 0x15, 0x16, 0x17) and not always: todo.append(start + 4)   # a "likely" slot only runs when taken
    else: todo.append(start + 4)
    while todo:
        v = todo.pop()
        while True:
            if v in seen: break
            seen.add(v)
            if len(seen) > 4000: return None
            w = img.w(v); op = w >> 26; r, wr = dec(w)
            if reg in r: uses[v] = w
            br, jmp = is_branch(w), op in (2, 3) or (op == 0 and w & 63 in (8, 9))
            if br or jmp:
                s = img.w(v + 4); sr, sw = dec(s)
                if reg in sr: uses[v + 4] = s
                dead = reg in sw
                if br:
                    off = w & 0xffff; off -= (off & 0x8000) << 1; t = v + 4 + 4 * off
                    if not dead: todo.append(t)
                    always = op == 4 and (w >> 21 & 31) == (w >> 16 & 31)
                    if always: break
                    if dead and op not in (0x14, 0x15, 0x16, 0x17): break
                    v += 8; continue
                if op == 2:
                    if dead: break
                    v = (w & 0x3ffffff) << 2; continue
                if op == 3 or w & 63 == 9:                 # call: s registers survive, the others do not (an argument is a use)
                    if 16 <= reg <= 23 or reg == 30:
                        if dead: break
                        v += 8; continue
                    if 4 <= reg <= 11 and not dead and (op != 3 or callee_reads(img, (w & 0x3ffffff) << 2, reg)): uses[v] = w
                    break
                if (w >> 21 & 31) != 31: return None       # jump table
                break
            if reg in wr: break
            v += 4
    return sorted(uses.items())


def const_of(img, v, reg, depth=700):
    """constant in reg at v: the nearest earlier write in the same function must be li"""
    if reg == 0: return 0
    for k in range(1, depth):
        w = img.w(v - 4 * k)
        if reg in dec(w)[1]:
            if w >> 26 in (9, 13) and (w >> 21 & 31) == 0:
                x = w & 0xffff
                return x - 0x10000 if w >> 26 == 9 and x & 0x8000 else x
            return None
        if w == 0x03e00008: return None
    return None


def patches(img, ids):
    out, left = {}, []
    for v in range(0, CODE_END, 4):
        w = img.w(v)
        if w >> 26 != 0x21 or w & 0xffff != F_ID: continue
        reg = w >> 16 & 31
        if v in SWITCH or v in BRANCH_CONST: out[v] = w & 0xffff0000 | F_BASE; continue
        u = follow(img, v, reg)
        if u is None: left.append('%06x not followed' % v); continue
        consts, other, again = [], [], []
        for a, x in u:
            if x >> 26 in (4, 5, 0x14, 0x15):
                o = x >> 16 & 31 if (x >> 21 & 31) == reg else x >> 21 & 31
                c = const_of(img, a, o)
                if c is not None: consts.append(c)
                elif (v, a) not in CONST_OK: other.append(a)
            elif x >> 26 in (0xa, 0xb, 0xe): pass          # range test / xor with a constant
            elif (v, a) in RELOAD: again += RELOAD[v, a]
            else: other.append(a)
        hit = sorted(set(consts) & ids)
        if not hit: continue
        if other: left.append('%06x also used as a number at %s' % (v, ' '.join('%06x' % a for a in other))); continue
        out[v] = w & 0xffff0000 | F_BASE
        for a, rt, rs in again: out[a] = 0x21 << 26 | rs << 21 | rt << 16 | F_ID
    return out, left


def main():
    here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, '..', '..', '..')
    org = Img(os.path.join(root, 'work', 'inject', 'in', 'BOOT.BIN'))
    js = json.load(open(os.path.join(here, '..', 'build', 'chars_lsw1.json')))
    ids = {r['lsw2_id'] for r in js['lsw1_roster'] if r.get('lsw2_id') is not None}
    out, left = patches(org, ids)
    for p in sys.argv[1:3]:
        b = bytearray(open(p, 'rb').read()); n, bad = 0, []
        for v, new in out.items():
            cur = struct.unpack_from('<I', b, v + 0x74)[0]
            if cur == new: continue
            if cur != org.w(v): bad.append('%06x' % v); continue
            struct.pack_into('<I', b, v + 0x74, new); n += 1
        open(p, 'wb').write(b)
        print('post_baseid: %s: %d words, %d tests read the base number; changed elsewhere: %s' % (os.path.basename(p), n, len(out), ' '.join(bad) or 'none'))
    if '-v' in sys.argv: print(*left, sep=chr(10))


if __name__ == '__main__': main()
