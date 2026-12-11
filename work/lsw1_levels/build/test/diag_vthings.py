"""Swap the level hook's scene name to LSW2's own stuff\vehicle_things before warping to the podrace (diagnosis)."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
mode = sys.argv[1] if len(sys.argv) > 1 else 'lsw2'
f = C.start()
lo, hi = 0x08804000 + 0x3ad700, 0x08804000 + 0x3ad700 + 0x80000
blob = f.read(lo, hi - lo); key = b'stuff\lsw1_vehicle_things.gsc\x00'
i = blob.find(key); print('string at', hex(lo + i) if i >= 0 else None)
if mode == 'lsw2' and i >= 0: f.write(lo + i, b'stuff\vehicle_things.gsc\x00')
aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
for k in range(10):
    print('t', k, 'area', lt.area(f), 'vthings %x' % f.read_u32(0x25c080), 'pool cur %x end %x' % (f.read_u32(0x25c0a4), f.read_u32(0x25c0a8)), flush=True)
    f.wait_frames(60)
__import__('killmine').killmine()
