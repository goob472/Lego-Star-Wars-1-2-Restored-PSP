"""Area C laser field: positions of the field / trigger objects and whether the player can walk across the field."""
import struct, time, math
def run(f, lt, tag):
    area = f.read_u32(lt.CUR_AREA); arr = f.read_u32(area + 0x250); n = f.read_u32(area + 0x1cc); sp = {}
    for k in range(n):
        g = f.read_u32(arr + 4 * k); ol = f.read_u32(g + 0x20) if g else 0; s = f.read_u32(ol + 0x24) if ol else 0; q = f.read_u32(s + 0xb4) if s else 0
        nm = f.read(q, 24).split(b'\0')[0].decode('latin-1') if q else ''
        if nm in ('force_field', 'force_field_null'): sp[nm] = (g, s)
    pos = lambda s: [round(v, 2) for v in struct.unpack('<3f', f.read(s + 0x30, 12))]
    print(tag, 'field pos', pos(sp['force_field'][1]), 'state', f.read_u32(sp['force_field'][0] + 0x24), '| trigger pos', pos(sp['force_field_null'][1]), 'state', f.read_u32(sp['force_field_null'][0] + 0x24), flush=True)
    pp = lambda: struct.unpack('<3f', f.read(f.player() + 0x6c, 12))
    fx, fy, fz = 2.0, 0.05, -2.6; res = []
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        st = (fx - dx * 1.6, fy, fz - dz * 1.6); f.teleport(*st, hold=0.4); time.sleep(0.4); best = None
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
            p0 = pp(); f.stick(sx, sy); time.sleep(0.2); f.stick(0, 0); time.sleep(0.15); p = pp()
            d = (p[0] - p0[0]) * dx + (p[2] - p0[2]) * dz
            if best is None or d > best[0]: best = (d, sx, sy)
            f.teleport(*st, hold=0.25); time.sleep(0.2)
        f.stick(best[1], best[2]); far = 0.0; t = time.time()
        while time.time() - t < 4:
            p = pp(); far = max(far, (p[0] - st[0]) * dx + (p[2] - st[2]) * dz); time.sleep(0.1)
        f.stick(0, 0); res.append(((dx, dz), round(far, 2)))
    print(tag, 'walk across the field from 1.6 units before it (direction, furthest distance; 3.2+ = crossed):', res, flush=True)
