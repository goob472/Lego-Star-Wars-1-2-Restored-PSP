"""LSW2 PSP (BOOT.BIN) area table (vaddr 0x24c164, 198 x 0x80) and level table (vaddr 0x2523dc, 28 x 0x70).
usage: lsw2_levels.py -> build/lsw2_levels.json + printout"""
import struct, json
OFF = 0x74
AREA, NAREA, ASZ = 0x24c164, 198, 0x80
LEVEL, NLEVEL, LSZ = 0x2523dc, 28, 0x70


def load(path='work/lsw2_psp_boot.bin'):
    return bytearray(open(path, 'rb').read())


def cstr(B, a):
    if not (0 < a < len(B) - OFF): return None
    e = B.find(b'\0', OFF + a); t = B[OFF + a:e]
    return t.decode('latin-1') if 0 < len(t) < 100 and all(32 <= c < 127 for c in t) else None


def areas(B):
    out = []
    for i in range(NAREA):
        o = OFF + AREA + i * ASZ
        w = struct.unpack_from('<32I', B, o)
        out.append(dict(index=i, path=cstr(B, w[0]), name=cstr(B, w[1]), words=['%x' % x for x in w]))
    return out


def area_list(B, v):
    out = []
    while True:
        x = struct.unpack_from('<h', B, OFF + v + 2 * len(out))[0]
        if x < 0 or len(out) > 40: break
        out.append(x)
    return out


def levels(B):
    out = []
    for i in range(NLEVEL):
        o = OFF + LEVEL + i * LSZ
        w = struct.unpack_from('<28I', B, o)
        out.append(dict(index=i, areas=area_list(B, w[0]) if w[0] > 0x200000 else [], path=cstr(B, w[1]), name=cstr(B, w[2]),
                        code=cstr(B, w[3]), words=['%x' % x for x in w]))
    return out


if __name__ == '__main__':
    B = load(); A = areas(B); L = levels(B)
    for l in L:
        print(l['index'], l['name'], l['code'], l['path'], [(a, A[a]['name']) for a in l['areas']])
    json.dump(dict(areas=A, levels=L), open('build/lsw2_levels.json', 'w'), indent=1)
