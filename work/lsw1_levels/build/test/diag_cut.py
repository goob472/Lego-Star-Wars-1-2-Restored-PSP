"""diagnostic: which cut-record bytes mark 'cut finished' on PSP. Queues Kamino_E's ep2_jango_intro like 0x19e7bc."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
aid = C.AREA['kamino_e']['id']
f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
area = f.read_u32(lt.CUR_AREA); n = f.read_u32(area + 0x10a8)
rec = None
for i in range(n):
    r = area + 0x8a8 + i * 0x100
    if C.cstr(f, r + 8, 64).lower() == 'ep2_jango_intro': rec = r
print('rec', hex(rec) if rec else None, 'n', n)
QCNT, QARR = 0x262868 - 0x5bfc, 0x6e4fc
i0 = f.read_u32(rec) - 0x40000000 if f.read_u32(rec) >= 0x40000000 else f.read_u32(rec)
i1 = f.read_u32(rec + 4)
print('inst', hex(i0), hex(i1))
snap = lambda: f.read(i0, 0x100) + f.read(i1, 0x100)
base = snap(); print('before', base.hex())
c = f.read_u32(QCNT); print('queue count', c)
f.write_u32(QARR + 4 * c, rec); f.write_u32(QCNT, c + 1)
prev = base; t0 = time.time()
while time.time() - t0 < 60:
    time.sleep(1)
    cur = snap()
    if cur != prev:
        diff = [(o, prev[o:o+4].hex(), cur[o:o+4].hex()) for o in range(0, 0x200, 4) if cur[o:o+4] != prev[o:o+4]]
        print('t=%d' % (time.time() - t0), 'q', f.read_u32(QCNT), 'area', lt.area(f), diff)
        prev = cur
print('after', snap().hex())
__import__('killmine').killmine()
