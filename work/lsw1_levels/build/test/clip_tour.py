"""Worst-case clipper load: teleport P1 along every walk / sock spline of an area and record the peak number of clipped meshes (limit 512),
meshes tested per frame, and the render stream high-water (limit printed)."""
import os, sys, time, struct, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n))
for a in sys.argv[1:]:
    try:
        aid = int(a) if a.isdigit() else C.AREA[a]['id']; f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
        while time.time() - t0 < 110 and not (lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
        time.sleep(4); f.write_u32(S['l1cg_max'], 0); s0 = U(S['l1cg_skipped']); area = U(lt.CUR_AREA)
        pts = []                                              # AI path nodes of the area: spline records area+0x26c locators fall back on pickups
        n, p = U(area + 0x270), U(area + 0x26c)
        base = F(U(0x2498dc) + 0x6c, 3); pts.append(base)
        for k in range(10):                                   # placed pickups: spread over the whole playable route
            q, c = U(area + 0x10d8 + 4 * k), U(area + 0x1100 + 4 * k)
            if 0x08800000 <= q < 0x0c000000 and c < 4000:
                st = int(os.environ.get('PSTRIDE', '0x34'), 16)
                for i in range(0, c, max(1, c // 12)):
                    v = F(q + i * st, 3)
                    if all(abs(x) < 3000 for x in v): pts.append(v)
        c0 = U(S['l1cg_calls']); n0 = U(0x25b104); time.sleep(1); per = (U(S['l1cg_calls']) - c0) / max(1, U(0x25b104) - n0); best = (0, base); lo = 99
        for v in pts[:60]:
            p1 = U(0x2498dc)
            for off in (0x6c, 0x90, 0x9c, 0xa8): f.write(p1 + off, struct.pack('<3f', v[0], v[1] + .2, v[2]))
            f.write_u32(S['l1cg_max'], 0); time.sleep(.45); n1 = U(0x25b104); t = time.time(); time.sleep(.25); lo = min(lo, (U(0x25b104) - n1) / (time.time() - t)); m = U(S['l1cg_max'])
            if m > best[0]: best = (m, v)
        print('CLIP %-16s spots %2d tested/frame at start %4d, peak clipped meshes %3d of 512 at %s, left out %d, stream %#x of %#x, min fps %.0f, alive %s' % (a, len(pts), per, best[0], [round(x) for x in best[1]], U(S['l1cg_skipped']) - s0, U(0x262868 - 0x55cc), U(0x262868 - 0x7a8c), lo, lt.area(f) == aid), flush=True)
    except Exception as e:
        print('CLIP', a, 'EXC', str(e)[:100], flush=True); __import__('killmine').killmine(); f = C.start()
__import__('killmine').killmine()
