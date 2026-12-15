"""Night version of a Mos Eisley area for the free-roam (FR) route (proof of concept: area A).

usage: python make_night_area.py <extracted area dir> <out root> [--level-dir episode_iv/moseisley_fr]
  in : <area dir>/<name>.psc .rtl .txt ... (e.g. levels/episode_iv/moseisley/moseisley_a)
  out: <out root>/levels/<level dir>/<name>/... (every file of the area, night ones changed) and
       <out root>/pairs_night_<name>.txt  (archive path = file, for add_files.py)

What changes (the real Mos Eisley level is untouched: fr_mode.c points the area at this copy only while FR is on):
  * <name>.psc DISP: every baked vertex colour (GE 8888, ABGR) is multiplied by NIGHT_TINT (alpha kept).
    Meshes without vertex colours are lit by the engine with the area's lights (.rtl).
  * <name>.rtl: each light record's two colour triples (+0x18, +0x24; 0x8c-byte records after the u32 version)
    are multiplied by LIGHT_TINT (ambient and directional lights become a dim blue moonlight).
  * <name>.txt settings block: background gradient (backr/g/b_top, _bottom, _x) set to a night sky, and the
    commented-out fog lines replaced by a dark blue distance fog.
Per-area dressing (DRESS, area A so far; areas are done one at a time):
  * lamps: warm light baked into the night colours of the world geometry (meshes wider than 3 units, or small ones
    lying away from the origin; instanced props, stored around the origin, are left alone) around each (x, y, z, radius): lit doorways and plazas.
  * crowd: ai/level.scp spawns more citizen groups at the start (citizens, cantina aliens, jawas over the area's
    TALK locators) and keeps up to `crowd` of them alive, now and then an alien instead of a citizen.
  * the creatures' models must be residents of the level while FR is on: fr_mode.c FR7 adds them (the FR level
    .txt in the archive is never read: FR keeps Mos Eisley's own level file).
  * creatures: extra .ai2 creature records (parked vehicles, droids) copied from a template record of the area,
    with a new name, position, yaw and the nav node of the nearest locator.
"""
import os, re, shutil, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'LSW1-PSP', 'tools'))
from nu20 import chunks
import disp

NIGHT_TINT = (0.34, 0.40, 0.62)          # baked colours: R, G, B multipliers
LIGHT_TINT = (0.38, 0.45, 0.70)          # engine lights
SKY = dict(backr_top=6, backg_top=10, backb_top=34, backr_bottom=0, backg_bottom=0, backb_bottom=4,
           backr_x=2, backg_x=6, backb_x=22)
FOG = dict(fognear=10, fogfar=48, fogr=8, fogg=12, fogb=30, foga=255)
WARM = (1.0, 0.70, 0.36)                 # lamp light colour (x the day colour)
LAMP_GAIN = 0.95

DRESS = {
    'moseisley_a': dict(
        lamps=[(-6.14, 0.0, -0.89, 2.4), (-3.96, 0.0, -3.71, 2.2), (5.19, 0.0, -12.93, 2.4), (3.6, 0.0, -15.3, 2.6),
               (3.0, 0.0, -11.1, 2.2), (-2.9, 0.0, -0.4, 2.2), (0.4, 0.0, -8.2, 2.6), (-0.4, 0.0, -12.2, 2.2),
               (6.9, 0.0, -15.9, 2.4)],
        # measured at 60 fps (night_shot.py): 10 kept alive and the creatures below. 16 alive, or 11 with 5 more
        # creatures, or 12 with 4, drop the area to 30 fps; so does one dewback.
        crowd=10,
        start=[('MosEisleyCitizen', 4), ('cantinaaliens', 2), ('jawa', 1)],
        # name, template record, character, x, z, yaw (u16 angle)
        # vehicles cost more per frame than people: with 10 alive, the original landspeeder and ONE more vehicle
        # (a podracer, Sebulba's pod or the flash speeder: each measured alone) hold 60 fps, two more drop to 30
        # (49 fps even with 6 alive). Model: lsw1_d3.c d3_night_vehicles (id 250).
        creatures=[('FR_Pod_1', 'Speeder_La_1', 'AnakinsPod', -1.12, -9.06, 0x2000),
                   ('FR_Gonk_4', 'GonkDroid_1', 'GonkDroid', 1.57, -4.0, 0x0000)]),
}


def night_psc(b, lamps=()):
    c, _ = chunks(b); cm = {t: (p, s) for t, p, s in c}
    dp, ds = cm['DISP']; d = bytearray(b[dp:dp + ds])
    done = set(); nv = 0; nl = 0; mesh_world = {}
    for m in disp.mesh_origins(bytes(d)):
        j = m + 4; vt = None; va = None
        while True:
            x = struct.unpack_from('<I', d, j)[0]; j += 4; cmd = x >> 24; a = x & 0xffffff
            if cmd == 0x12: vt = a
            elif cmd == 0x01: va = m + ((a - (1 << 24)) if a & 0x800000 else a)
            elif cmd == 0x04:
                n = a & 0xffff
                if vt is None or va is None: raise SystemExit('PRIM before VTYPE/VADDR in mesh %#x' % m)
                if vt >> 11 & 3: raise SystemExit('indexed draw in mesh %#x (not handled)' % m)
                size, F = disp.vlayout(vt)
                world = mesh_world.get(m)
                if world is None:
                    try:
                        pts = [v[:3] for _, vs in disp.decode_mesh(bytes(d), m)['strips'] for v in vs]
                        # world space: wide (> 3 units), or small but lying away from the origin (ground tiles,
                        # decals); instanced props are stored around the origin (a tile left unlit showed as a
                        # dark square inside a lamp's pool)
                        ext = max(max(q[0] for q in pts) - min(q[0] for q in pts), max(q[2] for q in pts) - min(q[2] for q in pts))
                        cx = (max(q[0] for q in pts) + min(q[0] for q in pts)) / 2; cz = (max(q[2] for q in pts) + min(q[2] for q in pts)) / 2
                        world = bool(pts) and (ext > 3 or (cx * cx + cz * cz) ** 0.5 > 2 * ext + 1)
                    except Exception: world = False
                    mesh_world[m] = world
                if 'c' in F:
                    off, fmt, _ = F['c']
                    if fmt != 'I': raise SystemExit('vertex colour format %#x in mesh %#x (only 8888 handled)' % (vt, m))
                    for k in range(n):
                        p = va + k * size + off
                        if p in done: continue
                        done.add(p); col = struct.unpack_from('<I', d, p)[0]
                        day = (col & 0xff, col >> 8 & 0xff, col >> 16 & 0xff)
                        lit = 0.0
                        if world and lamps and 'p' in F and F['p'][1] == 'f':
                            x, y, z = struct.unpack_from('<3f', d, va + k * size + F['p'][0])
                            for lx, ly, lz, lr in lamps:
                                q = ((x - lx) ** 2 + ((y - ly) * 0.6) ** 2 + (z - lz) ** 2) ** 0.5
                                if q < lr: lit = max(lit, (1 - q / lr) ** 2)
                            nl += lit > 0
                        r, g, bl = (min(255, int(c * t + c * w * LAMP_GAIN * lit))
                                    for c, t, w in zip(day, NIGHT_TINT, WARM))
                        struct.pack_into('<I', d, p, (col & 0xff000000) | bl << 16 | g << 8 | r); nv += 1
                va += n * size
            elif cmd == 0x0b: break
    print('  psc: %d vertex colours tinted, %d lit by %d lamps' % (nv, nl, len(lamps)))
    return b[:dp] + bytes(d) + b[dp + ds:]


def night_rtl(b):
    d = bytearray(b); n = (len(d) - 4) // 0x8c; k = 0
    for i in range(n):
        r = 4 + i * 0x8c
        for o in (0x18, 0x24):
            v = struct.unpack_from('<3f', d, r + o)
            if any(v):
                struct.pack_into('<3f', d, r + o, *(x * t for x, t in zip(v, LIGHT_TINT))); k += 1
    print('  rtl: %d light colours tinted' % k)
    return bytes(d)


def night_txt(t):
    a = t.index('settings_start'); e = t.index('settings_end', a); s = t[a:e]
    for key, v in SKY.items():
        s, k = re.subn(r'(?m)^(\s*)%s=\S+' % key, r'\g<1>%s=%d' % (key, v), s)
        if k != 1: raise SystemExit('txt: %s: %d matches' % (key, k))
    s = re.sub(r'(?m)^//\s*fog\w*=\S*\r?\n', '', s)
    nl = '\r\n' if '\r\n' in t else '\n'
    s = s.rstrip() + nl + ''.join('\t%s=%s%s' % (k, v, nl) for k, v in FOG.items())
    print('  txt: night sky gradient, fog %s' % FOG)
    return t[:a] + s + t[e:]


def night_level_scp(t, dress):
    nl = '\r\n' if '\r\n' in t else '\n'
    line = ('\t\tCreateCreatures "mingroupsize=1" "maxgroupsize=2" "locator_group=Talk" "type=%s" "script=citizen"'
            ' "addtoset=2"' + nl)
    a = t.index('state Start'); e = t.index('SetState "Update"', a)
    body = t[a:e]
    k0 = len(re.findall(r'type=MosEisleyCitizen', body))
    body = re.sub(r'[ \t]*CreateCreatures "mingroupsize=1"[^\n]*type=MosEisleyCitizen[^\n]*\n', '', body)
    i = body.index('CreateCreatures "locator=Storm_Patrol_0"'); i = body.rindex(nl, 0, i) + len(nl)
    body = body[:i] + ''.join(line % ty for ty, n in dress['start'] for _ in range(n)) + nl + body[i:]
    t = t[:a] + body + t[e:]
    old = 'if NumInSetAlive "2" < 8 goto ReinforceCitizen'
    if t.count(old) != 1: raise SystemExit('level.scp: citizen reinforce line not found')
    t = t.replace(old, 'if Random < 0.35 and%s\t\tif NumInSetAlive "2" < %d goto ReinforceCitizenAlien%s'
                  '\t\tif NumInSetAlive "2" < %d goto ReinforceCitizen' % (nl, dress['crowd'], nl, dress['crowd']))
    print('  level.scp: start %d -> %d citizen groups %s, keep %d alive'
          % (k0, sum(n for _, n in dress['start']), dress['start'], dress['crowd']))
    return t


AI2_CREATURE = 0xa5


def ai2_locators(d):
    """name -> (x, y, z, nav node): LSW2 locator records {name[16], pos[3], yaw u16, u16, node u16, ..} of 0x2e."""
    out = {}
    for m in re.finditer(rb'(?:TALK|SPAWN|WOMPRAT|STORM_\w+|PARK_LOC|EXIT_BASE)[_0-9A-Z]*\x00', d):
        i = m.start()
        out[d[i:i + 16].split(b'\0')[0].decode()] = struct.unpack_from('<3f', d, i + 16) + (struct.unpack_from('<H', d, i + 32)[0],)
    return out


def night_ai2(d, dress):
    if not dress['creatures']: return d
    locs = ai2_locators(d)
    for name in set(c[1] for c in dress['creatures']):
        i = d.find(name.encode() + b'\0')
        if i < 0 or d.find(name.encode() + b'\0', i + 1) >= 0: raise SystemExit('ai2: template %s not found once' % name)
    def is_rec(j):
        nm = d[j:j + 16].split(b'\0')[0]
        return j >= 4 and len(nm) > 1 and all(32 < c < 127 for c in nm)
    i = d.find(dress['creatures'][0][1].encode() + b'\0')
    while is_rec(i - AI2_CREATURE): i -= AI2_CREATURE
    start = i; n = struct.unpack_from('<I', d, start - 4)[0]; end = start + n * AI2_CREATURE
    if not all(is_rec(start + k * AI2_CREATURE) for k in range(n)) or is_rec(end): raise SystemExit('ai2: creature list not found')
    recs = b''
    for name, tpl, char, x, z, yaw in dress['creatures']:
        t = d.find(tpl.encode() + b'\0'); r = bytearray(d[t:t + AI2_CREATURE])
        best = min(locs.items(), key=lambda kv: (kv[1][0] - x) ** 2 + (kv[1][2] - z) ** 2)
        r[0:16] = name.encode().ljust(16, b'\0'); r[32:48] = char.encode().ljust(16, b'\0')
        struct.pack_into('<3f', r, 0x40, x, best[1][1], z)
        struct.pack_into('<H', r, 0x4c, yaw); struct.pack_into('<H', r, 0x4c + 0x17, best[1][3])
        recs += bytes(r)
    print('  ai2: %d creatures + %s' % (n, ', '.join(c[0] for c in dress['creatures'])))
    return d[:start - 4] + struct.pack('<I', n + len(dress['creatures'])) + d[start:end] + recs + d[end:]


def main():
    a = sys.argv[1:]

    level_dir = 'episode_iv/moseisley_fr'
    if '--level-dir' in a: i = a.index('--level-dir'); level_dir = a[i + 1]; del a[i:i + 2]
    src, out = a
    name = os.path.basename(os.path.normpath(src)).lower()
    arch = 'levels/%s/%s' % (level_dir, name)
    pairs = []
    for root, _, files in os.walk(src):
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(root, f), src).replace('\\', '/').lower()
            dst = os.path.join(out, arch, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
            b = open(os.path.join(root, f), 'rb').read()
            dress = DRESS.get(name)
            if rel == name + '.psc': b = night_psc(b, dress['lamps'] if dress else ())
            elif dress and rel == 'ai/level.scp': b = night_level_scp(b.decode('latin-1'), dress).encode('latin-1')
            elif dress and rel == 'ai/%s.ai2' % name: b = night_ai2(b, dress)
            elif rel == name + '.rtl': b = night_rtl(b)
            elif rel == name + '.txt': b = night_txt(b.decode('latin-1')).encode('latin-1')
            open(dst, 'wb').write(b)
            pairs.append('%s/%s=%s' % (arch, rel, os.path.abspath(dst)))
    p = os.path.join(out, 'pairs_night_%s.txt' % name)
    open(p, 'w').write('\n'.join(pairs) + '\n')
    print('%d files -> %s (%s)' % (len(pairs), os.path.join(out, arch), p))


if __name__ == '__main__':
    main()
