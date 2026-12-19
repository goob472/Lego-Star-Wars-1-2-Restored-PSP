r"""LSW1's five weapon stand-in models for the extras Tea cups, Brushes, Big / Classic / Silly Blasters as one small PSP scene
(stuff\icons\lsw1_extras.psc), used by lsw1_install.py; src/lsw1_extras.c loads it with every LSW1 level. It also holds
LSW1's "crate", the crate droids are dropped in (CreateCreatures "crate_height=", #166; lsw1_extras.c lsw1_crate_pre).

LSW1 keeps them in stuff\things.gsc (ELF model list 0x35fdb0, entries 0x25..0x29). Here that scene is cut down to MODELS
(the five specials and the crate) (their objects, materials and textures, renumbered) and goes through the normal scene converter.

usage (check only): python mk_weapons.py THINGS.gsc OUT.psc      (cwd LSW1-PSP)"""
import os, struct, sys
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'LSW1-PSP', 'tools')
MODELS = ['mug', 'brush', 'blaster_bigger', 'blaster_classic', 'blaster_silly', 'crate']   # order = src/lsw1_extras.c EX_MODEL; crate: #166


def subset(g):
    """(gsc bytes with only MODELS, its object list for gen_disp)"""
    import geom, nu20
    c = {t: (p, s) for t, p, s in nu20.chunks(g)[0]}
    nt = g[c['NTBL'][0] + 12:sum(c['NTBL'])]; sp, ip = c['SPEC'][0], c['INST'][0]; op, os_ = c['OBJ0']
    spec = {}
    for k in range(struct.unpack_from('<I', g, sp + 8)[0]):
        r = g[sp + 16 + k * 80:sp + 96 + k * 80]; nm = struct.unpack_from('<I', r, 68)[0]
        spec[nt[nm:nt.index(b'\0', nm)].decode('latin-1').lower()] = r
    objs = geom.ps2_objects(g[op:op + os_], op); mats = []; texs = []; new = []; inst = b''; specs = b''; names = b''
    for n, name in enumerate(MODELS):
        r = spec[name]; ii = struct.unpack_from('<I', r, 64)[0]; i = g[ip + 16 + ii * 80:ip + 96 + ii * 80]
        t = struct.unpack_from('<4I', i, 64); o = objs[t[0] & 0xffff]
        if len(o['parts']) < 1 or o.get('node'): raise ValueError('%s: unexpected object' % name)
        parts = []
        for p in o['parts']:
            if p['material'] not in mats: mats.append(p['material'])
            parts.append(dict(p, material=mats.index(p['material'])))
        new.append(dict(o, parts=parts))
        inst += i[:64] + struct.pack('<4I', n, t[1], 0, t[3])
        specs += r[:64] + struct.pack('<2I', n, len(names)) + r[72:]
        names += name.encode() + b'\0'
    ms = b''
    for m in mats:
        e = bytearray(g[c['MS00'][0] + 16 + m * 464:c['MS00'][0] + 16 + (m + 1) * 464]); tx = struct.unpack_from('<i', e, 0x1a4)[0]
        if struct.unpack_from('<i', e, 0x168)[0]: raise ValueError('material %d is linked to another one' % m)
        if tx >= 0:
            if tx not in texs: texs.append(tx)
            struct.pack_into('<i', e, 0x1a4, texs.index(tx))
        ms += e
    ts = b''; p = c['TST0'][0] + 16; at = []                       # texture records: u32 size, u32 pad length, pad, data
    for k in range(struct.unpack_from('<I', g, c['TST0'][0] + 8)[0]):
        d, pad = struct.unpack_from('<2I', g, p); at.append((p + 8 + pad, d)); p += 8 + pad + d
    for k in texs:
        a, d = at[k]; pad = -(len(ts) + 24) % 16; ts += struct.pack('<2I', d, pad) + bytes(pad) + g[a:a + d]
    names += bytes(-len(names) % 4)

    def ch(tag, n, body):
        body += bytes(-len(body) % 16); return tag + struct.pack('<3I', 16 + len(body), n, 0) + body
    out = g[:16]; w = names + bytes(-(len(names) + 12) % 16)
    out += b'NTBL' + struct.pack('<2I', 12 + len(w), len(names)) + w
    out += ch(b'TST0', len(texs), ts) + ch(b'MS00', len(mats), ms) + g[op:op + os_] + ch(b'INST', len(MODELS), inst) + ch(b'SPEC', len(MODELS), specs)
    for t in ('SST0', 'INID'):
        if t in c: out += g[c[t][0]:sum(c[t])]
    out = bytearray(out); struct.pack_into('<i', out, 4, -len(out)); return bytes(out), new


def build(gsc_path, out):
    """-> psc bytes (cwd = LSW1-PSP, as for every scene conversion)"""
    if TOOLS not in sys.path: sys.path.insert(0, TOOLS)
    import contextlib, io, geom, gen_disp, install_lsw1_levels as I
    g, objs = subset(open(gsc_path, 'rb').read()); src = out + '.gsc'; open(src, 'wb').write(g)
    real = geom.ps2_objects; geom.ps2_objects = lambda o, off=0: [dict(x, parts=[dict(p) for p in x['parts']]) for x in objs]
    try:
        with contextlib.redirect_stdout(io.StringIO()): gen_disp.build_scene(src, I.TEMPLATE, out)
    finally: geom.ps2_objects = real; os.remove(src)
    return open(out, 'rb').read()


if __name__ == '__main__':
    d = build(sys.argv[1], sys.argv[2]); import nu20
    print(len(d), [(t, s) for t, _, s in nu20.chunks(d)[0]])
