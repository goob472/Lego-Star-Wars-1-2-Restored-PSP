"""Kamino D: walk through the real door to Kamino C (door10out) and watch whether the player stays in C."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, steer
lt = C.lt; f = C.start()
aid = C.AREA['kamino_d']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.2)
time.sleep(8)
pp = lambda: struct.unpack('<3f', f.read(f.player() + 0x6c, 12))
done = lambda: lt.area(f) != aid or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff
DOOR = 0x002531dc + 0x08804000 if f.read(0x2531dc, 1) is None else 0x002531dc
old = f.read(0x2531dc, 16)
f.write(0x2531dc, b'door10out' + bytes(7)) if hasattr(f, 'write') else [f.write_u32(0x2531dc + 4 * k, struct.unpack_from('<I', b'door10out' + bytes(7), 4 * k)[0]) for k in range(4)]
print('crossed: arrival door was', old, 'now', f.read(0x2531dc, 16), flush=True)
f.write_u32(lt.NEXT_LEVEL, C.AREA['kamino_c']['id'])
t0 = time.time(); seen = []
while time.time() - t0 < 40:
    a = lt.area(f); nx = f.read_u32(lt.NEXT_LEVEL); p = f.player()
    pos = [round(v, 2) for v in struct.unpack('<3f', f.read(p + 0x6c, 12))] if p > 0x08800000 else None
    if not seen or seen[-1][0] != (a, nx): seen.append(((a, nx), round(time.time() - t0, 1), pos)); print('t=%.1f area %d next %s pos %s' % (time.time() - t0, a, hex(nx), pos), flush=True)
    time.sleep(0.4)
p = f.player(); print('END area', lt.area(f), 'pos', [round(v, 2) for v in struct.unpack('<3f', f.read(p + 0x6c, 12))] if p > 0x08800000 else None)
__import__('killmine').killmine()
