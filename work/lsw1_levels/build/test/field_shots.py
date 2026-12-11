"""Window captures of the area C laser field from four sides (visual check only, no walking)."""
import os, time, struct
import wincap
def run(f, lt, tag):
    area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc)
    for k in range(n):
        g = f.read_u32(arr + 4 * k); ol = f.read_u32(g + 0x20) if g else 0; s = f.read_u32(ol + 0x24) if ol else 0; q = f.read_u32(s + 0xb4) if s else 0
        nm = f.read(q, 24).split(b'\0')[0].decode('latin-1') if q else ''
        if nm in ('force_field', 'force_field_null'):
            print(tag, nm, 'state', f.read_u32(g + 0x24), 'pos', [round(v, 2) for v in struct.unpack('<3f', f.read(s + 0x30, 12))], flush=True)
    D = os.environ.get('SHOTDIR', '.')
    for i, (dx, dz) in enumerate(((2.5, 0), (-2.5, 0), (0, 2.5), (0, -2.5))):
        f.teleport(2.0 + dx, 0.05, -2.6 + dz, hold=0.4); time.sleep(3.0)
        wincap.grab(os.path.join(D, 'field_%s_%d.png' % (tag, i)), 0.45)
