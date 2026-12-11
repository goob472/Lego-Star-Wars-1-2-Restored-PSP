"""Run-time character records: box values from the .txt files (+0x28..), of every entry; LSW1 copies against the LSW2 entry of the same name."""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start()
try:
    ents = f.read_u32(f.read_u32(0x25bec8) + 0x20); n = f.read_u32(f.read_u32(0x25bec8)); d = f.read(ents, n * 0x48); T = {}
    for i in range(n):
        r = d[i * 0x48:(i + 1) * 0x48]; p = struct.unpack_from('<I', r, 0xc)[0]; nm = C.cstr(f, p, 40) if p else ''
        v = tuple(round(x, 2) for x in struct.unpack_from('<5f', r, 0x28)); x = struct.unpack_from('<I', r, 0x20)[0]
        T.setdefault(nm.lower().removeprefix('l1'), []).append((i, nm, v))
    for k, L in T.items():
        if L[-1][0] >= 240: print(k, *[(i, v) for i, _, v in L], '' if len({v for _, _, v in L}) == 1 else 'DIFFER', 'DEFAULT' if L[-1][2][1:3] == (0.5, -0.5) else '')
finally: __import__('killmine').killmine()
