r"""Workstream C post patch: raise LSW2's character count 240 -> 242 + N (N = LSW1-only characters,
work/lsw1_levels/build/chars_lsw1.json) where it means "entries of the character table". Copy of
work/diner/tools/char_count_patch.py (same 19 sites, which raises them to 242 for the Diner build; not edited) with
the count taken from the json. Plain word replacements in segment 0 (file offset = vaddr + 0x74), refuses unexpected
bytes, leaves already patched files alone.

Raised: APICharacterSysInit count 0xf5ba8 (every array it allocates is sized from it), the 10 name lookups (so level
.txt / .ai2 names of LSW1 characters resolve), id bounds checks (0xfa614, 0x100b78, 0x110c24, 0x1dfa1c = the shop
purchase bound), and the loops over the moved arrays (0xf71cc table+state init, 0xf7350 models, 0x11427c state grid
slot init, 0x1fecf8 pointer array clear).
NOT raised (as the Diner): 0xffadc (rebuild of the unlocked list from the 256-bit save field: ids >= 242 never have
bits there, lsw1_char_usable answers for them), 0x15228c / 0x152324 (240-entry buffers, one on the stack: raising
would overflow; random/hub playable picks among LSW2 ids), 0x1dec54 (32-slot area list).
E1 (notes/E1.md) also patches, from OUT/gen/chars_lsw1_post.json (written by gen_chars.py next to the files):
  0x114144, 0x1141bc  `slti s2,128` boot grid loop cap (0x113ef4) -> grid record count (126 + LSW1 roster); the
                      draw position array it bounds (0x381630 vec2[128]) is moved to lsw1_grid_pos (moves_chars.txt)
  0x1ad908            `slti a1,a2,255` in script model callback 0x1ad8ec (skips ids >= 255) -> total count; id 255 is
                      the unused placeholder entry, so the scripts' 0xff "none" still finds no model there
  0x24a490 (byte)     columns of the character list 0x24a48c (+4): 20 -> layout cols
  0x25c19c (float)    gp-0x66cc, scale of the character list (read by 0xffb44 only): 0.5675 -> layout scale
                      (same on-screen footprint as LSW2's 20 x 7 grid, see gen_chars.grid_layout)
NOT patched: 0x1141cc/0x1141f4 `slti 128` (the s16[128] unlocked list 0x24a37c: LSW1 ids never enter it).

usage: python work/lsw1_levels/tools/post_chars.py BOOT.BIN EBOOT.BIN     (in place)
       python work/lsw1_levels/tools/post_chars.py --check FILE
"""
import os, struct, sys, json

OFF = 0x74
JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'chars_lsw1.json')
SITES = [  # vaddr, what
    (0x000f5ba8, 'ori a2,zero,count -> APICharacterSysInit'),
    (0x0011776c, 'name lookup'), (0x001920c8, 'name lookup'), (0x00196be4, 'name lookup'),
    (0x001ad654, 'name lookup'), (0x001b6398, 'name lookup'), (0x001b645c, 'name lookup'),
    (0x001b8d8c, 'name lookup'), (0x001b916c, 'name lookup'), (0x001b9a00, 'name lookup'),
    (0x001fa930, 'name lookup'),
    (0x000f71cc, 'init loop: table + state array'),
    (0x000f7350, 'free loop: model array'),
    (0x0011427c, 'loop: state array grid slot'),
    (0x001fecf8, 'clear loop: pointer array'),
    (0x000fa614, 'id bounds check'), (0x00100b78, 'id bounds check'),
    (0x00110c24, 'id bounds check'), (0x001dfa1c, 'id bounds check (shop purchase)'),
]


# E1 sites: (vaddr, original word, what, key in chars_lsw1_post.json) - slti rt,rs,imm with the original immediate
E1_SLTI = [(0x00114144, 0x2a450080, 'boot grid loop cap', 'grid_count'),
           (0x001141bc, 0x2a450080, 'boot grid loop cap (delay slot)', 'grid_count'),
           (0x001ad908, 0x28c500ff, 'script model callback id bound', 'total')]
E1_COLS = (0x0024a490, 0x14)            # byte +4 of the character list 0x24a48c
E1_SCALE = (0x0025c19c, 0x3f1147ae)     # f32 0.5675, seg1 .sdata (gp-0x66cc)


def count():
    j = json.load(open(JSON))
    return j['first'] + len(j['chars'])


def post_info(path):
    p = os.path.join(os.path.dirname(os.path.abspath(path)), 'gen', 'chars_lsw1_post.json')
    if not os.path.exists(p): sys.exit('%s missing (written by tools/gen_chars.py)' % p)
    return json.load(open(p))


def seg_off(B, va):
    ph = struct.unpack_from('<I', B, 0x1c)[0]; n = struct.unpack_from('<H', B, 0x2c)[0]
    for i in range(n):
        t, off, v, _, fsz, _, _, _ = struct.unpack_from('<8I', B, ph + 32 * i)
        if t == 1 and v <= va < v + fsz: return off + va - v
    sys.exit('0x%x not in a loaded segment' % va)


def patch_e1(B, path, info, check):
    """returns (to patch, already patched)"""
    n = done = 0
    for a, orig, what, k in E1_SLTI:
        w = struct.unpack_from('<I', B, OFF + a)[0]; new = (orig & 0xffff0000) | info[k]
        if info[k] > 0x7fff: sys.exit('%s: %s value too large' % (path, k))
        if w == new: done += 1; continue
        if w != orig: sys.exit('%s: 0x%x (%s) is %08x, expected %08x' % (path, a, what, w, orig))
        if not check: struct.pack_into('<I', B, OFF + a, new)
        n += 1
    # Stock grid layout (the owner): the columns byte and the scale float are never patched; only checked to be stock.
    a, orig = E1_COLS
    if B[OFF + a] != orig: sys.exit('%s: 0x%x columns byte is %d, expected stock %d' % (path, a, B[OFF + a], orig))
    done += 1
    a, orig = E1_SCALE; w = struct.unpack_from('<I', B, seg_off(B, a))[0]
    if w != orig: sys.exit('%s: 0x%x scale is %08x, expected stock %08x' % (path, a, w, orig))
    done += 1
    return n, done


def patch(path, new, check):
    B = bytearray(open(path, 'rb').read()); n = done = 0
    for a, what in SITES:
        w = struct.unpack_from('<I', B, OFF + a)[0]
        op = w >> 26
        if op not in (0x0a, 0x0d) or (op == 0x0d and (w >> 21) & 31):     # slti, or ori rt,zero,imm
            sys.exit('%s: 0x%x is not slti/li (%08x)' % (path, a, w))
        imm = w & 0xffff
        if imm == new: done += 1; continue
        if imm != 0xf0: sys.exit('%s: 0x%x has immediate 0x%x, expected 0xf0' % (path, a, imm))
        if not check: struct.pack_into('<I', B, OFF + a, (w & 0xffff0000) | new)
        n += 1
    info = post_info(path)
    if info['total'] != new: sys.exit('%s: gen/chars_lsw1_post.json total %d != json %d (rerun the build)' % (path, info['total'], new))
    n2, d2 = patch_e1(B, path, info, check)
    if check:
        print('%s: %d to patch, %d already patched; E1 grid/layout sites: %d to patch, %d already' % (path, n, done, n2, d2))
        return
    open(path, 'wb').write(B)
    print('%s: character count -> %d at %d sites (%d already); grid cap %d, model id bound %d, layout %d cols x %.4f '
          '(%d E1 sites, %d already)' % (path, new, n, done, info['grid_count'], info['total'], info['cols'], info['scale'], n2, d2))


if __name__ == '__main__':
    args = sys.argv[1:]; chk = '--check' in args; new = count()
    if new > 0x7fff: sys.exit('count too large')
    for f in [x for x in args if x != '--check']: patch(f, new, chk)
