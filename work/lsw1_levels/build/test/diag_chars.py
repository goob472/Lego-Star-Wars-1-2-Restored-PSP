"""list live characters in an area: index, type (+0xf22), flags +0x20c, team +0x208, pos, hp; usage: diag_chars.py area [wait_s]"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
area = sys.argv[1]; w = float(sys.argv[2]) if len(sys.argv) > 2 else 3
via = sys.argv[3] if len(sys.argv) > 3 else None     # warp to this area first (e.g. the level's intro) and wait
f = C.start(); aid = C.AREA[area]['id']; f.write_u32(lt.NEXT_LEVEL, C.AREA[via]['id'] if via else aid)
print('reached', lt.wait_area(f, aid, 300, presses_max=0)); time.sleep(w)
base = f.read_u32(C.CHARS); n = f.read_u32(C.NCHARS)
pl = [f.read_u32(0x2498dc + 4 * k) for k in range(2)]
for k in range(min(n, 64)):
    c = base + k * C.CSTRIDE
    fl = f.read_u32(c + 0x20c)
    if not fl & 1: continue
    e = f.read_u32(c + 0x64); nm = C.cstr(f, f.read_u32(e + 0xc), 40) if e > 0x08800000 else '?'
    print('%-26s' % nm, end=' ')
    print('%2d %s type %3d fl %08x team %08x hp %d pos %s' % (k, 'P%d' % pl.index(c) if c in pl else '  ', (f.read_u32(c + 0xf20) >> 16) & 0xffff,
          fl, f.read_u32(c + 0x208), (f.read_u32(c + 0xf34) >> 8) & 0xff, [round(f.read_f32(c + o), 2) for o in (0x6c, 0x70, 0x74)]))
__import__('killmine').killmine()
