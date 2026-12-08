r"""Raise LSW2's character count 240 -> 242 where it really means "entries of the character table", for the
expanded table (gen_chars_ext.py + inject.py --move in build_diner.sh). Same style as net_patch.py: plain word
replacements in segment 0, file offset = vaddr + 0x74, refuses unexpected bytes, leaves patched files alone.

Raised: APICharacterSysInit count (its arrays are allocated from it), name lookups (so "dexter"/"wa7" resolve),
id bounds checks, and the loops over the three moved per-character arrays.
NOT raised (on purpose):
  0xffadc   unlock bitfield walk (NPCs are never unlocked; save format unchanged)
  0x15228c  copies a u16[240] list from a game struct, and 0x152324 fills a 240-word STACK buffer (frame 0x3d0):
            raising either would overflow; they only pick among playable characters
  0x1dec54  walks a 32-slot area list (allocated 0x80 bytes at 0x151330) in step with array 0x1430c8
Usage: python work/diner/tools/char_count_patch.py FILE [FILE ...]   (in place - give it a copy)
       python work/diner/tools/char_count_patch.py --check FILE
"""
import struct, sys

OFF = 0x74
NEW = 242
SITES = [  # vaddr, what
    (0x000f5ba8, 'ori a2,zero,count -> APICharacterSysInit'),
    (0x0011776c, 'name lookup'), (0x001920c8, 'name lookup'), (0x00196be4, 'name lookup'),
    (0x001ad654, 'name lookup'), (0x001b6398, 'name lookup'), (0x001b645c, 'name lookup'),
    (0x001b8d8c, 'name lookup'), (0x001b916c, 'name lookup'), (0x001b9a00, 'name lookup'),
    (0x001fa930, 'name lookup'),
    (0x000f71cc, 'init loop: table + state array'),
    (0x000f7350, 'free loop: model array 0x1269b8'),
    (0x0011427c, 'loop: state array'),
    (0x001fecf8, 'clear loop: array 0x1430c8'),
    (0x000fa614, 'id bounds check'), (0x00100b78, 'id bounds check'),
    (0x00110c24, 'id bounds check'), (0x001dfa1c, 'id bounds check'),
]


def patch(path, check):
    B = bytearray(open(path, 'rb').read()); n = done = 0
    for a, what in SITES:
        w = struct.unpack_from('<I', B, OFF + a)[0]
        op = w >> 26
        if op not in (0x0a, 0x0d) or (op == 0x0d and (w >> 21) & 31):     # slti, or ori rt,zero,imm
            sys.exit('%s: 0x%x is not slti/li (%08x)' % (path, a, w))
        imm = w & 0xffff
        if imm == NEW: done += 1; continue
        if imm != 0xf0: sys.exit('%s: 0x%x has immediate 0x%x, expected 0xf0' % (path, a, imm))
        if not check: struct.pack_into('<I', B, OFF + a, (w & 0xffff0000) | NEW)
        n += 1
    if check: print('%s: %d to patch, %d already patched' % (path, n, done)); return
    open(path, 'wb').write(B)
    print('%s: character count -> %d at %d sites (%d already)' % (path, NEW, n, done))


if __name__ == '__main__':
    args = sys.argv[1:]; chk = '--check' in args
    for f in [x for x in args if x != '--check']: patch(f, chk)
