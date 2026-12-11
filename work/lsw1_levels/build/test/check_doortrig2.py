"""door-trigger probe: teleport P1 onto a pad ONCE, then watch (no presses): P1/P2 position, pad/door states and the
port's runtime state (g_ndt 0x3eb210, g_dt 0x3eb214 stride 0x74: def, door, pad[12]). usage: [area door pad1 pad2 time]"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
a = sys.argv[1:]
area, door, pad1, pad2 = a[:4] if len(a) >= 4 else ('negotiations_a', 'mini_door1', 'mini_pad_1', 'mini_pad_2')
limit = float(a[4]) if len(a) > 4 else 30
SYMS = {}
for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')):
    p = l.split()
    if len(p) == 2: SYMS[p[1]] = int(p[0], 16)
def gizmo(f, name):
    ar = f.read_u32(lt.CUR_AREA); arr = f.read_u32(ar + 0x250); n = f.read_u32(ar + 0x1cc)
    for k in range(min(n, 500)):
        g = f.read_u32(arr + 4 * k)
        if C.cstr(f, g, 32).lower() == name.lower(): return g
f = C.start()
aid = C.AREA[area]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(90)
d, p1, p2 = gizmo(f, door), gizmo(f, pad1), gizmo(f, pad2)
print('door %x pad1 %x pad2 %x' % (d or 0, p1 or 0, p2 or 0))
ndt = f.read_u32(SYMS['g_ndt']); g = SYMS['g_dt']
print('g_ndt', ndt, [('%x' % f.read_u32(g + i * 0x74 + 4), ['%x' % f.read_u32(g + i * 0x74 + 8 + 4 * k) for k in range(2)]) for i in range(min(ndt, 8))])
pp = lambda q: [round(f.read_f32(q + o), 2) for o in (0x6c, 0x70, 0x74)] if q > 0x08800000 else None
st = lambda x: (f.read_u32(x + 0x24), (f.read_u32(x + 0x88) >> 24) & 0xff, '%x' % f.read_u32(x + 0x38))
pos = [f.read_f32(p1 + 0x10 + 4 * i) for i in range(3)]
print('pad1 pos', [round(v, 2) for v in pos], 'pad2 pos', [round(f.read_f32(p2 + 0x10 + 4 * i), 2) for i in range(3)])
# like a player walking up: stand near the pads so the partner follows, then step onto pad 1
f.teleport(pos[0] + 0.8, pos[1] + 0.2, pos[2] - 2.0, hold=1.0)
import struct
def tp2(x, y, z, hold=1.0):
    q = f.read_u32(0x2498dc + 4); end = time.time() + hold
    while True:
        blk = bytearray(f.read(q + 0x6c, 0x48))
        for off in (0x6c, 0x90, 0x9c, 0xa8): blk[off - 0x6c: off - 0x6c + 12] = struct.pack('<3f', x, y, z)
        f.write(q + 0x6c, bytes(blk))
        if time.time() >= end: break
tp2(pos[0] - 0.8, pos[1] + 0.2, pos[2] - 2.0)
for k in range(6):
    q = f.read_u32(0x2498dc + 4); print('  approach p2', pp(q), flush=True); time.sleep(1)
f.teleport(pos[0], pos[1] + 0.2, pos[2], hold=1.0)
t0 = time.time(); ok = False
while time.time() - t0 < limit:
    pl = [f.read_u32(0x2498dc + 4 * k) for k in range(2)]
    print('t=%4.1f p1 %s p2 %s pad1 %s pad2 %s door %s' % (time.time() - t0, pp(pl[0]), pp(pl[1]), st(p1), st(p2), st(d)), flush=True)

    if f.read_u32(d + 0x24) != 0 or not ((f.read_u32(d + 0x88) >> 24) & 2): ok = True; break
    time.sleep(1)
__import__('killmine').killmine()
print('RESULT:', 'PASS' if ok else 'FAIL')
