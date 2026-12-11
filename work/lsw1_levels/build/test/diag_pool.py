import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
names = sys.argv[1:] or ['podrace_a']
f = C.start()
print('hub pool cur %x end %x free %d' % (f.read_u32(0x25c0a4), f.read_u32(0x25c0a8), f.read_u32(0x25c0a8) - f.read_u32(0x25c0a4)))
for n in names:
    aid = C.AREA[n]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
    lt.wait_area(f, aid, 150, presses_max=0)
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    f.wait_frames(60)
    c, e = f.read_u32(0x25c0a4), f.read_u32(0x25c0a8)
    print('%s pool cur %x end %x free %d  vthings %x' % (n, c, e, e - c, f.read_u32(0x25c080)))
__import__('killmine').killmine()
