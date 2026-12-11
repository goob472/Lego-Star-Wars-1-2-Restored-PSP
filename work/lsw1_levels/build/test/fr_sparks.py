"""Area C (direct warp): the scanner specials spark1..4 - flags, positions; capture; then set 'complete' by hand and capture."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; f = C.start(); D = os.environ.get('SHOTDIR', '.')
f.write_u32(lt.NEXT_LEVEL, 22); lt.wait_area(f, 22, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(5); area = f.read_u32(lt.CUR_AREA); p = f.read_u32(area + 0x7f8); print('special list', hex(p), 'words before', [hex(f.read_u32(area + 0x7f8 + o)) for o in (-8, -4, 4, 8)])
sp = {}; n = f.read_u32(area + 0x7f0)
def nameof(r):
    raw = f.read(r, 200)
    for o in range(0, 200, 4):
        q = struct.unpack_from('<I', raw, o)[0]
        if 0x08800000 <= q < 0x0c000000:
            try: b = f.read(q, 24).split(bytes(1))[0]
            except Exception: continue
            if 3 < len(b) < 24 and all(32 < c < 127 for c in b): return o, b.decode()
    return None, ''
for i in range(n):
    r = p + i * 200; o, nm = nameof(r)
    if i < 3: print('rec', i, hex(r), 'name at', o, nm)
    if 'spark' in nm.lower() or nm.lower() == 'chair_01': sp[nm] = r
def show(tag):
    for nm, r in sorted(sp.items()):
        raw = f.read(r, 200); print(tag, nm, hex(r), 'flags+0x20 %04x' % struct.unpack_from('<H', raw, 0x20)[0], 'pos', [round(v, 2) for v in struct.unpack_from('<3f', raw, 0x30)], 'words', ' '.join('%08x' % w for w in struct.unpack_from('<10I', raw, 0)))
show('before')
f.teleport(21.5, 0.05, 4.67, hold=0.4); time.sleep(3); wincap.grab(os.path.join(D, 'spark_a.png'), 0.6)
if 'hold' in sys.argv: input()
__import__('killmine').killmine()
