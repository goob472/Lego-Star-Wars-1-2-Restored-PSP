"""Diner party after leaving a vehicle level: from its status screen (players gone) and straight from the play area (pause quit)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
h = lambda a: struct.unpack('<h', f.read(a, 2))[0]
def go(a, want=None, s=110):
    want = want or a; f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < s:
        if lt.area(f) == want and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: return True
        time.sleep(.3)
    return False
def party():
    out = []
    for i in range(2):
        p = f.read_u32(0x2498dc + 4 * i)
        if not 0x08800000 < p < 0x0c000000: out.append(None); continue
        d = f.read_u32(f.read_u32(p + 0x64) + 0x20); out.append((h(p + 0xf22), hex(f.read_u32(d + 4)), [round(x, 1) for x in struct.unpack('<3f', f.read(p + 0x6c, 12))], 'sp', round(struct.unpack('<f', f.read(d + 0x10, 4))[0], 2)))
    return out
print_hub = lambda: struct.unpack('<2i', f.read(0x24a4b0, 8))
for play, status in [x for x in ((224, 227), (265, None), (268, None), (266, 267), (180, None)) if len(sys.argv) < 2 or str(x[0]) in sys.argv]:
    f = C.start(); print('V load', play, go(play), 'party', party(), flush=True); time.sleep(5)
    if status: print('V status', go(status), 'last', struct.unpack('<2i', f.read(S['last_c1'], 4) + f.read(S['last_c2'], 4)), 'ctx', struct.unpack('<i', f.read(S['ctx_level'], 4))[0], flush=True); time.sleep(3)
    print('V hub pair', print_hub(), 'diner', go(0xb0, 59), flush=True); time.sleep(6); print('V', play, 'via', status, 'diner party', party(), flush=True)
__import__('killmine').killmine()
