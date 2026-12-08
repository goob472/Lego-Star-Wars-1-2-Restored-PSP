r"""build_hd.py - optional "HD textures" data file, built from the user's OWN PS2 and PSP discs.

No game art ships with the mod: every upgraded texture is read from the user's extracted PS2 files here.

  python build_hd.py --ps2 PS2_EXTRACT --psp PSP_EXTRACT --out OUTDIR [--dat] [--base-mods work\hubmod]

PS2_EXTRACT / PSP_EXTRACT: folders extracted from GAME.DAT (PS2) and pspdat.dat (PSP) with tools\ttdat.py.
Writes OUTDIR\hd_mods\<archive path> for every upgraded scene. With --dat it also builds OUTDIR\pspdat.dat from
the ORIGINAL PSP archive + the normal mod files (--base-mods, same as tools\build_pspdat.py) + the HD files,
using tools\ttdat.py replace/verify. The normal build (output\) is never touched.

Phase 1 (UI, what the GameCube/Wii PPSSPP pack covers, used only as a reference): studs, hearts, hint icons,
character-select rings, target reticle (stuff/things), stuff/ps2_bits.
Skipped on purpose: stuff/icons (PS2 is the same 64x64 size), levels/titles and levels/status (PSP versions
already fill the 480x272 screen; the title is also framed differently on PS2).
"""
import argparse, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hd_tex, hd_char

LEVEL_MAX = 256
CHAR_MAX = 128   # characters are ~80 px tall on the 480x272 screen; 256 adds memory for little visible gain  # largest texture side used for level scenes (memory / frame-rate budget)

# (archive path of the PSP scene, archive path of the PS2 scene, max texture size)
UI_SCENES = [
    ('stuff/things.psc', 'stuff/things.gsc', 256),
    ('stuff/ps2_bits.psc', 'stuff/ps2_bits.gsc', 256),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ps2', required=True); ap.add_argument('--psp', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--dat', action='store_true'); ap.add_argument('--root', default=None, help='project root (for --dat)')
    ap.add_argument('--base-mods', default=None)
    ap.add_argument('--psp-chars'); ap.add_argument('--ps2-chars')
    ap.add_argument('--char-max', type=int, default=CHAR_MAX)
    ap.add_argument('--ui-only', action='store_true', help='phase 1 only (UI textures)')
    a = ap.parse_args()
    root = a.root or os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
    base_mods = a.base_mods or os.path.join(root, 'work', 'hubmod')
    mods = os.path.join(a.out, 'hd_mods'); total = 0
    scenes = list(UI_SCENES)
    if not a.ui_only:  # phase 2: every level scene present on both discs (title/status screens excluded)
        root_l = os.path.join(a.psp, 'levels')
        for dp, _, fs in os.walk(root_l):
            for f in sorted(fs):
                if not f.lower().endswith('.psc'): continue
                rel = os.path.relpath(os.path.join(dp, f), a.psp).replace(os.sep, '/')
                if rel.lower().startswith(('levels/titles/', 'levels/status/')): continue
                g = rel[:-4] + '.gsc'
                if os.path.exists(os.path.join(a.ps2, *g.split('/'))): scenes.append((rel, g, LEVEL_MAX))
    for psp_rel, ps2_rel, mx in scenes:
        # start from the mod's own version of a scene when it has one (so HD never undoes a mod edit)
        own = os.path.join(base_mods, *psp_rel.split('/'))
        psc = open(own if os.path.exists(own) else os.path.join(a.psp, *psp_rel.split('/')), 'rb').read()
        gsc = open(os.path.join(a.ps2, *ps2_rel.split('/')), 'rb').read()
        try:
            new, n, grow = hd_tex.build(psc, gsc, mx, log=lambda *x: None)
        except Exception as e:  # never break the build on one odd scene: keep the original
            print('%-24s skipped (%s)' % (psp_rel, e)); continue
        if n == 0: continue
        dst = os.path.join(mods, *psp_rel.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(new); total += grow
        print('%-60s %3d textures upgraded, +%d bytes' % (psp_rel, n, grow))
    # phase 3: characters (.phg <- .ghg); --ps2-chars/--psp-chars = folders extracted with ttdat filter chars/
    if a.psp_chars and a.ps2_chars:
        base_b = grow_b = 0; nchar = 0
        for dp, _, fs in os.walk(os.path.join(a.psp_chars, 'chars')):
            for f in sorted(fs):
                if not f.lower().endswith('.phg'): continue
                p = os.path.join(dp, f); rel = os.path.relpath(p, a.psp_chars).replace(os.sep, '/')
                g = os.path.join(a.ps2_chars, *rel.split('/'))[:-3] + 'ghg'
                phg = open(p, 'rb').read(); base_b += len(phg)
                if not os.path.exists(g): continue
                try: new, n, grow = hd_char.build(phg, open(g, 'rb').read(), a.char_max, log=lambda *x: None)
                except Exception as e: print('%-60s skipped (%s)' % (rel, e)); continue
                if not n: continue
                dst = os.path.join(mods, *rel.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
                open(dst, 'wb').write(new); grow_b += grow; nchar += 1
        ratio = (base_b + grow_b) / float(base_b)
        print('characters: %d models upgraded, +%d bytes (%.1f%%); use patch_pool.py --ratio %.4f' % (nchar, grow_b, 100 * (ratio - 1), ratio))
        open(os.path.join(a.out, 'pool_ratio.txt'), 'w').write('%.4f\n' % ratio)
    print('total extra texture memory: %d bytes' % total)
    if not a.dat: return
    base = base_mods
    src = os.path.join(root, 'LEGO Star Wars II - PSP', 'PSP_GAME', 'USRDIR', 'pspdat.dat')
    tt = os.path.join(root, 'tools', 'ttdat.py')
    merged = tempfile.mkdtemp(prefix='hd_merge_')
    try:
        for d in (base, mods):  # HD files win; they never overlap the normal mod files in phase 1
            for dp, _, fs in os.walk(d):
                for f in fs:
                    rel = os.path.relpath(os.path.join(dp, f), d); t = os.path.join(merged, rel)
                    os.makedirs(os.path.dirname(t), exist_ok=True); shutil.copy2(os.path.join(dp, f), t)
        out = os.path.join(a.out, 'pspdat.dat')
        subprocess.check_call([sys.executable, tt, 'replace', src, out, merged])
        subprocess.check_call([sys.executable, tt, 'verify', out, merged])
        print('OK:', out)
    finally:
        shutil.rmtree(merged, ignore_errors=True)


if __name__ == '__main__':
    main()
