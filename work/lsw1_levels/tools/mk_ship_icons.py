r"""LSW1's six ship HUD icons as PSP icon scenes (stuff\icons\<name>.psc), used by lsw1_install.py.

LSW1 keeps them in stuff\vehicle_things.gsc (ELF icon list 203..208): one 64x64 8-bit textured square each, in the same
units as every character icon of both games (a face is +-0.2134, the frame +-0.2515). LSW2 loads one small scene per
party character (0xf71e0: stuff\icons\<icon name>.gsc) with two specials, <name> and <name>1 (a black copy).
Each file here is one of LSW2's own ship icon scenes with LSW1's texture, size and names put in; nothing else changes.

usage (check only): python mk_ship_icons.py VEHICLE_THINGS.gsc TEMPLATE.psc OUTDIR"""
import math, os, struct, sys
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'LSW1-PSP', 'tools')
TEMPLATE = 'stuff/icons/mini_e3_jedi_starfighter_icon.psc'      # its names are longer than any of ours
# file / special name -> LSW1 character that shows it (LSW1 ELF character table +0x5a)
ICONS = [('green_pod_icon', 'AnakinsPod_Green'), ('red_starfighter_icon', 'JediStarfighter_Red_Ep3'),
         ('red_gunship_icon', 'RepublicGunship'), ('blue_pod_icon', 'AnakinsPod'),
         ('yellow_starfighter_icon', 'JediStarfighter_Yellow_Ep3'), ('green_gunship_icon', 'RepublicGunship_Green')]
H = 0.2133600115776062                                          # half size of LSW2's icon squares (0x3e5a7b0b)


def _chunks(b):
    import nu20
    return {t: (p, s) for t, p, s in nu20.chunks(b)[0]}


def lsw1_icon(g, name):
    """(half width, half height, 64x64 palette indices, 256 rgba) of one special of vehicle_things.gsc"""
    import geom, tst0
    c = _chunks(g); nt = g[c['NTBL'][0] + 12:sum(c['NTBL'])]; sp, ip, (op, os_) = c['SPEC'][0], c['INST'][0], c['OBJ0']
    for k in range(struct.unpack_from('<I', g, sp + 8)[0]):
        inst, nm = struct.unpack_from('<II', g, sp + 16 + k * 80 + 64)
        if nt[nm:nt.index(b'\0', nm)].decode('latin-1').lower() == name: break
    else: raise ValueError('no special %s' % name)
    o = geom.ps2_objects(g[op:op + os_], op)[struct.unpack_from('<I', g, ip + 16 + inst * 80 + 64)[0]]
    if len(o['parts']) != 1: raise ValueError('%s: not a single square' % name)
    part = o['parts'][0]; x0, y0, _, x1, y1, _ = o['bounds']
    v = part['batches'][0]['v']
    if len(v) != 4 or any((q[3] > 0.5) != (q[0] > 0) or (q[4] > 0.5) != (q[1] < 0) for q in v): raise ValueError('%s: unexpected square' % name)
    mp = c['MS00'][0] + 16 + part['material'] * 464             # PS2 material record; the icons use texture == material
    tx, _ = tst0.parse_ps2(g[c['TST0'][0]:sum(c['TST0'])]); t = tst0.decode_ps2(tx[part['material']])
    del mp
    if (t['w'], t['h'], t['bpp']) != (64, 64, 8): raise ValueError('%s: texture is %s' % (name, (t['w'], t['h'], t['bpp'])))
    return (x1 - x0) / 2, (y1 - y0) / 2, t['idx'], t['clut']


def make(template, g, name):
    import tst0
    b = bytearray(template); c = _chunks(template); hw, hh, idx, clut = lsw1_icon(g, name)
    # names: same start offsets, zero padded
    p, s = c['NTBL']; old = bytes(b[p + 12:p + s]); first = old[:old.index(b'\0')]; q = old.index(b'\0', len(first) + 1)
    second = old[len(first) + 1:q]
    if second != first + b'1' or len(name) > len(first): raise ValueError('template names %r' % old)
    b[p + 12:p + 12 + len(first) + 1 + len(second)] = name.encode().ljust(len(first) + 1, b'\0') + (name + '1').encode().ljust(len(second), b'\0')
    # texture: one 64x64 8-bit, same layout as the template's (swizzled)
    p, s = c['TST0']; n, = struct.unpack_from('<I', b, p + 8); r = struct.unpack_from('<10I', b, p + 12)
    if n != 1 or r[:7] != (5, 8, 3, 1, 64, 64, 1): raise ValueError('template texture %r' % (r,))
    px = p + 12 + 28 + r[7] + 16; cl = p + 12 + 36 + r[9]
    if cl != px + 4096: raise ValueError('template texture layout')
    b[px:px + 4096] = tst0.swizzle(bytes(idx), 64, 64)
    b[cl:cl + 1024] = b''.join(bytes(k) for k in (list(clut) + [(0, 0, 0, 0)] * 256)[:256])
    # size: every (x, y) float pair of +-H (4 corners of both squares, their boxes) and the bounding radii
    npair = nrad = 0; near = lambda v, w: abs(v - w) < 1e-5; a0, a1 = c['BNDS'][0] + 16, len(b) - 4; a = a0
    while a < a1:
        x, y = struct.unpack_from('<2f', b, a)
        if near(abs(x), H) and near(abs(y), H):
            struct.pack_into('<2f', b, a, hw if x > 0 else -hw, hh if y > 0 else -hh); npair += 1; a += 8; continue
        if near(x, H * math.sqrt(2)): struct.pack_into('<f', b, a, math.sqrt(hw * hw + hh * hh)); nrad += 1
        a += 4
    if npair < 12 or nrad < 4: raise ValueError('template geometry: %d pairs, %d radii' % (npair, nrad))
    return bytes(b)


def build(template, g):
    if TOOLS not in sys.path: sys.path.insert(0, TOOLS)
    return {name: make(template, g, name) for name, _ in ICONS}


if __name__ == '__main__':
    res = build(open(sys.argv[2], 'rb').read(), open(sys.argv[1], 'rb').read()); os.makedirs(sys.argv[3], exist_ok=True)
    for k, v in res.items():
        open(os.path.join(sys.argv[3], k + '.psc'), 'wb').write(v); print(k, len(v))
