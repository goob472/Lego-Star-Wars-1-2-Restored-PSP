"""Credits area 195 loaded directly: stock list, then LSW1's list (lsw1_credits_on forced). Reads the parsed list."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; D = os.environ.get('SHOTDIR', '.')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
def fl(f, a): return struct.unpack('<f', f.read(a, 4))[0]
def dump(f, tag):
    h = f.read_u32(0x25dfb8); out = []; e = h
    print(tag, 'area', lt.area(f), 'head', hex(h), 'len', fl(f, 0x25d7dc), 'state', f.read_u32(0x384658), 'alpha', fl(f, 0x25dfb0), 'timer', fl(f, 0x25dfac), 'loads', f.read_u32(S['lsw1_credits_loads']), flush=True)
    for i in range(6):
        if not 0x08800000 <= e < 0x0c000000: break
        t = f.read_u32(e); out.append((f.read(e + 0x14, 1)[0], C.cstr(f, t, 40) if t else None, [round(x, 3) for x in struct.unpack('<3f', f.read(e + 4, 12))], f.read(e + 0x10, 4).hex())); e += 0x18
    for o in out: print('   ', o, flush=True)
f = C.start()
mode = sys.argv[1]
f.write_u32(lt.NEXT_LEVEL, 195); t0 = time.time()
while time.time() - t0 < 90 and not (lt.area(f) == 195 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff):
    if mode == 'lsw1': f.write_u32(S['lsw1_credits_on'], 1)
    time.sleep(0.02)
for k in range(4):
    time.sleep(6); dump(f, mode); wincap.grab(os.path.join(D, 'crt_%s_%d.png' % (mode, k)), 0.5)
__import__('killmine').killmine()
