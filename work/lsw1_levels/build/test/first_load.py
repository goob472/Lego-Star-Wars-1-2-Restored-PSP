"""Why is the first area change ~48 s? Idle N s in the hub, then warp; sample the program counter and area fields while waiting."""
import os, sys, time, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; idle = int(sys.argv[1]); seq = sys.argv[2:]; time.sleep(idle)
for s in seq:
    aid = int(s); n0 = U(0x25b104); t0 = time.time(); f.write_u32(lt.NEXT_LEVEL, aid); log = []; last = None
    while time.time() - t0 < 100:
        st = (lt.area(f), hex(U(lt.NEXT_LEVEL)), round(struct.unpack('<f', f.read(0x25cf80, 4))[0], 1))
        if st != last: log.append((round(time.time() - t0, 1), U(0x25b104) - n0) + st); last = st
        if st[0] == aid and st[1] == '0xffffffff': break
        time.sleep(.2)
    print('idle', idle, 'to', aid, 'took %.1f s' % (time.time() - t0), log[:12], flush=True); time.sleep(6)
__import__('killmine').killmine()
