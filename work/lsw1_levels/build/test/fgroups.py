"""Force object list per area: single / grouped, and whether each group takes the shared-centre path (a part flagged 0x200)."""
import os, sys, struct, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); B = 0x08804000
def u(a): return f.read_u32(a)
def u16(a): x = u(a & ~3); return (x >> (8 * (a & 2))) & 0xffff
for a in sys.argv[1:]:
    aid = int(a) if a.isdigit() else C.AREA[a]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 90 and not (lt.area(f) == aid and u(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.5)
    time.sleep(8)
    try:
     n = u(0x25e238); print(a, 'n', n, [hex(u(0x3a3068 + 4 * i)) for i in range(min(n, 6))], hex(u(0x25c4a0)), flush=True)
     R = lambda p: p; kinds = {}; G = {}
     for i in range(n):
         o = R(u(0x3a3068 + 4 * i)); t = R(u(o + 0x40)); ty = u(t + 4); g = u16(t + 10); kinds[ty] = kinds.get(ty, 0) + 1
         if ty == 1: G.setdefault(g, []).append(u16(t + 12))
     tab = R(u(R(u(0x25c4a0)) + 0x808)); out = []; work = 0
     for g, fl in sorted(G.items()):
         c = u(tab + g * 0x350 + 0x340); q = []
         for i in range(c):
             p = R(u(tab + g * 0x350 + 4 * i)); fl2 = u16(R(u(p + 0x40)) + 12)
             if fl2 & 9 and not fl2 & 0x800: q.append(fl2)
         out.append((g, len(fl), c, any(x & 0x200 for x in q))); work += len(fl) * c
     print(a, 'types', kinds, 'part visits/frame max', work, '\n  (group, pieces, parts, shared)', out, flush=True)
    except Exception as e: print(a, 'ERR', e, flush=True)
__import__('killmine').killmine()
