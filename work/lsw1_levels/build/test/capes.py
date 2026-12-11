"""LSW1 party characters seen from several sides (capes, hair): capes.py AREA.. ; pictures of the window"""
import os, sys, time, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C, wincap
lt = C.lt; f = C.start(); U = f.read_u32; s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
def w16(a, v): x = U(a & ~3); s = 8 * (a & 2); f.write_u32(a & ~3, (x & ~(0xffff << s)) | (v & 0xffff) << s)
try:
  for A in [int(x) for x in sys.argv[1:]]:
    f.write_u32(lt.NEXT_LEVEL, A); t = time.time()
    while time.time() - t < 90 and not (lt.area(f) == A and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(int(os.environ.get('SETTLE', 12))); ids = []
    for i in range(8):
        c = U(0x2498dc + 4 * i)
        if 0x08800000 < c < 0x0c000000: ids.append((i, s16(c + 0xf22), s16(c + 0xf64), [round(f.read_f32(c + o), 2) for o in (0x6c, 0x70, 0x74)], hex(struct.unpack('<H', f.read(c + 0x28a, 2))[0]), hex(struct.unpack('<H', f.read(c + 0x68, 2))[0])))
    print('AREA', A, ids, flush=True)
    for k in range(6):
        for i in range(2):
            c = U(0x2498dc + 4 * i)
            if c:
                for o in (0x28a, 0x68, 0x6a): w16(c + o, k * 0x10000 // 6)
        f.wait_frames(6); wincap.grab(os.path.join(HERE, 'shots', 'cape_%d_%d.png' % (A, k)), 0.2); print(k, hex(struct.unpack('<H', f.read(U(0x2498dc) + 0x28a, 2))[0]))
finally: __import__('killmine').killmine()
