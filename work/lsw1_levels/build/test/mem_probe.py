import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start(); snaps = {}
for n in sys.argv[1:]:
    aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    f.wait_frames(200, timeout=60)
    snaps[n] = f.read(0x25c000, 0x400) + f.read(0x25de00, 0x100)
names = list(snaps)
for o in range(0, 0x500, 4):
    v = [struct.unpack_from('<I', snaps[n], o)[0] for n in names]
    if len(set(v)) > 1 and all(0x08800000 <= x < 0x0c000000 for x in v):
        print(hex((0x25c000 + o) if o < 0x400 else (0x25de00 + o - 0x400)), [hex(x) for x in v])
__import__('killmine').killmine()
