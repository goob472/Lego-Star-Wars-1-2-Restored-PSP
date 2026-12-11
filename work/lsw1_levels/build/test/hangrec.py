import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); A = 0x36b5c8; aid = int(sys.argv[1]); f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time(); last = None; H = []
try:
    while time.time() - t0 < 40:
        g = f.read_u32(0x25c4a0); raw = f.read(g, 0x1200)
        if raw != last: H.append((time.time() - t0, g, raw)); last = raw
except Exception as e: print('stop %.1f' % (time.time() - t0), type(e).__name__)
for t, g, raw in H[-14:]:
    w = struct.unpack('<%dI' % (len(raw) // 4), raw)
    print('%.1f' % t, hex(g), 'id', hex(w[0x11c // 4]), 'mem %x/%x' % (w[0x104 // 4], w[0x108 // 4]), '10cc.. ', [hex(x) for x in w[0x10c0 // 4:0x1110 // 4]], 'nz', sum(1 for x in w if x))
t, g, raw = H[-1]; w = struct.unpack('<%dI' % (len(raw) // 4), raw)
print('last record, words that look odd:'); prev = H[-3][2] if len(H) > 2 else raw
for o in range(0x0, 0x1200, 16):
    q = w[o // 4:o // 4 + 4]
    if any(q) and (o < 0x140 or o > 0x7d0): print(hex(o), [hex(x) for x in q])
__import__('killmine').killmine()
