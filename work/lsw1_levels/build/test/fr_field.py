"""Area C (Mos Eisley bar): list gizmos with the special names their records point at (to find the force field)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start()
f.write_u32(lt.NEXT_LEVEL, 22); lt.wait_area(f, 22, 150, presses_max=0); t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(5)
def cs(a, n=40):
    try: b = f.read(a, n)
    except Exception: return None
    s = b.split(b'\0')[0]
    return s.decode('latin-1') if 2 < len(s) < 36 and all(32 < c < 127 for c in s) else None
def names_from(p, depth=0):
    """p may be a special record (name pointer at +0xb4) or point to one"""
    out = []
    if not (0x08800000 <= p < 0x0c000000): return out
    try: q = f.read_u32(p + 0xb4)
    except Exception: return out
    n = cs(q) if 0x08800000 <= q < 0x0c000000 else None
    if n: out.append(n)
    return out
area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc); print('area', lt.area(f), 'gizmos', n)
for k in range(min(n, 200)):
    g = f.read_u32(arr + 4 * k)
    if not g: continue
    raw = f.read(g, 0x140); found = []
    for o in range(0x20, 0x140, 4):
        p = struct.unpack_from('<I', raw, o)[0]
        for nm in names_from(p): found.append((hex(o), nm))
        if 0x08800000 <= p < 0x0c000000 and not names_from(p):          # one more level: pointer to an object list
            try: sub = f.read(p, 0x60)
            except Exception: continue
            for o2 in range(0, 0x60, 4):
                for nm in names_from(struct.unpack_from('<I', sub, o2)[0]): found.append(('%s->%s' % (hex(o), hex(o2)), nm))
    nm = cs(g) or ''
    if found or nm: print(k, repr(nm), 'type', raw[0x22], 'state', struct.unpack_from('<i', raw, 0x24)[0], found[:8])
__import__('killmine').killmine()
