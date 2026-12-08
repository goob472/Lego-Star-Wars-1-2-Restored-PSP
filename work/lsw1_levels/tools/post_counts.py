r"""Post patch (workstream A1): raise LSW2's area count 197 -> 197+m and level count 32 -> 32+n at the sites that
must see the appended LSW1 records (tables.md 3.2 / 4.3). char_count_patch.py style: plain `slti` immediates in
segment 0 (file offset = vaddr + 0x74), every original instruction verified before patching (refuses on any
mismatch), already patched files are left alone. m and n come from work/lsw1_levels/build/manifest.json.

Raised, area count (`slti x,197`):
  0x11478c  boot init 0x113ef4: outer loop over all areas (+0 clamp, +4 |0x200, +0x30/+0x31 level/index, +0x46/47)
  0x1173f4  0x11735c find area by name (optionally within a level)
  0x198a38  0x197990 script/door `level=` area-name lookup (Diner doors name LSW1 areas)
  0x19f3a0  0x19f304 name -> area index
  0x1b7c70  0x1b7c1c name -> area index
  0x127998  0x127644 status-area music (flag 0x40): the new _Status areas get the status music too
Raised, level count (`slti x,32`):
  0x1146b0  boot init: inner loop "which level lists this area" -> area +0x30/+0x31 (required)
  0x19d188  0x19ccdc boot: parse levels\<dir>\<file>.txt (coins, time trial, music, CHARACTER LIST) per level
  0x198bd0  0x197990 script parameter level id 0 <= x < count -> s8 +0x82
Kept on purpose: 0x12fde4 (194..196 range check), 0x15bd00 (sound preload jump table, new ids take the default),
0x114664 (level init loop: the new records are pre-filled by gen_lsw1_tables.py; raising it would point +0x40 into
other save fields) and every other `slti 32` level loop of tables.md 3.2 (LSW2 save records, hub, extras).

usage: python work/lsw1_levels/tools/post_counts.py FILE [FILE ...]     (in place)
       python work/lsw1_levels/tools/post_counts.py --check FILE
"""
import os, sys, json, struct

OFF = 0x74
L1 = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
AREA_SITES = [0x11478c, 0x1173f4, 0x198a38, 0x19f3a0, 0x1b7c70, 0x127998]
LEVEL_SITES = [0x1146b0, 0x19d188, 0x198bd0]
# the exact original words (slti rt,rs,imm) - verified against work/inject/in/BOOT.BIN (analysis text.dis)
ORIG = {0x11478c: 0x28c700c5, 0x1173f4: 0x2a8400c5, 0x198a38: 0x2a1200c5, 0x19f3a0: 0x2a2400c5,
        0x1b7c70: 0x2a4400c5, 0x127998: 0x2a0400c5,
        0x1146b0: 0x29670020, 0x19d188: 0x28840020, 0x198bd0: 0x28850020}


def counts():
    m = json.load(open(os.path.join(L1, 'build', 'manifest.json')))
    na = m['first_area'] + m['num_areas']; nl = m['first_level'] + m['num_levels']
    if m['first_area'] != 197 or m['first_level'] != 32: sys.exit('post_counts: manifest bases are not 197/32')
    if not (197 < na < 0x8000 and 32 < nl <= 128): sys.exit('post_counts: bad totals %d/%d' % (na, nl))
    return na, nl


def patch(path, check, na, nl):
    B = bytearray(open(path, 'rb').read()); n = done = 0
    for a in AREA_SITES + LEVEL_SITES:
        new = na if a in AREA_SITES else nl
        w = struct.unpack_from('<I', B, OFF + a)[0]
        want = (ORIG[a] & 0xffff0000) | new
        if w == want: done += 1; continue
        if w != ORIG[a]:
            sys.exit('%s: 0x%x is %08x, expected %08x (slti ...,%d) or %08x: not patched'
                     % (path, a, w, ORIG[a], ORIG[a] & 0xffff, want))
        if not check: struct.pack_into('<I', B, OFF + a, want)
        n += 1
    if check: print('%s: %d to patch, %d already patched' % (path, n, done)); return
    open(path, 'wb').write(B)
    print('%s: area count -> %d (%d sites), level count -> %d (%d sites); %d patched now, %d already'
          % (path, na, len(AREA_SITES), nl, len(LEVEL_SITES), n, done))


if __name__ == '__main__':
    args = sys.argv[1:]; chk = '--check' in args
    files = [x for x in args if x != '--check']
    if not files: sys.exit(__doc__)
    na, nl = counts()
    for f in files: patch(f, chk, na, nl)
