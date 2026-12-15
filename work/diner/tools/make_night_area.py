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


def night_psc(b):
    c, _ = chunks(b); cm = {t: (p, s) for t, p, s in c}
    dp, ds = cm['DISP']; d = bytearray(b[dp:dp + ds])
    done = set(); nv = 0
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
                if 'c' in F:
                    off, fmt, _ = F['c']
                    if fmt != 'I': raise SystemExit('vertex colour format %#x in mesh %#x (only 8888 handled)' % (vt, m))
                    for k in range(n):
                        p = va + k * size + off
                        if p in done: continue
                        done.add(p); col = struct.unpack_from('<I', d, p)[0]
                        r = int((col & 0xff) * NIGHT_TINT[0]); g = int((col >> 8 & 0xff) * NIGHT_TINT[1])
                        bl = int((col >> 16 & 0xff) * NIGHT_TINT[2])
                        struct.pack_into('<I', d, p, (col & 0xff000000) | bl << 16 | g << 8 | r); nv += 1
                va += n * size
            elif cmd == 0x0b: break
    print('  psc: %d vertex colours tinted' % nv)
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
            if rel == name + '.psc': b = night_psc(b)
            elif rel == name + '.rtl': b = night_rtl(b)
            elif rel == name + '.txt': b = night_txt(b.decode('latin-1')).encode('latin-1')
            open(dst, 'wb').write(b)
            pairs.append('%s/%s=%s' % (arch, rel, os.path.abspath(dst)))
    p = os.path.join(out, 'pairs_night_%s.txt' % name)
    open(p, 'w').write('\n'.join(pairs) + '\n')
    print('%d files -> %s (%s)' % (len(pairs), os.path.join(out, arch), p))


if __name__ == '__main__':
    main()
