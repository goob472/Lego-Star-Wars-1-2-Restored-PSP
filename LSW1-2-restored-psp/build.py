"""Build everything from source, starting from your own original LSW2 PSP disc folder (US, ULUS10155).

    python build.py --psp "PATH/TO/LEGO Star Wars II - PSP"            full build + installer data
    python build.py --psp ... --game                                   also write a ready game folder to build/game

Steps
  1. build/EBOOT.BIN   tools/build_eboot.py (zig 0.17.1 needed: set LSW2_ZIG or put zig on PATH)
  2. build/PARAM.SFO   MEMSIZE=1 (extended memory on PSP-2000/3000/Go)
  3. build/hub/        tools/hubmod.py on the original Cantina files from pspdat.dat
  4. build/pspdat.dat  tools/ttdat.py replace (original archive is only read) + verify
  5. installer/data/main.js   tools/make_installer_data.py
Your disc folder is never modified.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
T = os.path.join(ROOT, 'tools')
sys.path.insert(0, T)
import ttdat  # noqa: E402

HUB_PREFIX = 'levels/map/map/'


def sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def run(*cmd):
    print('>', ' '.join(os.path.basename(c) if i < 2 else c for i, c in enumerate(cmd)))
    subprocess.check_call([sys.executable] + list(cmd))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--psp', required=True, help='original extracted LSW2 PSP folder (UMD_DATA.BIN + PSP_GAME)')
    ap.add_argument('--out', default=os.path.join(ROOT, 'build'))
    ap.add_argument('--game', action='store_true', help='also assemble a complete game folder in OUT/game')
    ap.add_argument('--data-out', default=os.path.join(ROOT, 'installer', 'data', 'main.js'), help='installer data file')
    a = ap.parse_args()
    psp = os.path.abspath(a.psp)
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    sysdir = os.path.join(psp, 'PSP_GAME', 'SYSDIR')
    arc = os.path.join(psp, 'PSP_GAME', 'USRDIR', 'pspdat.dat')

    run(os.path.join(T, 'build_eboot.py'), '--boot', os.path.join(sysdir, 'BOOT.BIN'), '--out', os.path.join(out, 'eboot'))
    shutil.copyfile(os.path.join(out, 'eboot', 'EBOOT.BIN'), os.path.join(out, 'EBOOT.BIN'))
    run(os.path.join(T, 'sfo.py'), 'setint', os.path.join(psp, 'PSP_GAME', 'PARAM.SFO'), os.path.join(out, 'PARAM.SFO'), 'MEMSIZE', '1')

    orig = os.path.join(out, 'orig_hub')
    shutil.rmtree(orig, ignore_errors=True)
    run(os.path.join(T, 'ttdat.py'), 'extract', arc, orig, HUB_PREFIX)
    hub = os.path.join(out, 'hub')
    shutil.rmtree(hub, ignore_errors=True)
    run(os.path.join(T, 'hubmod.py'), orig, hub)

    newarc = os.path.join(out, 'pspdat.dat')
    run(os.path.join(T, 'ttdat.py'), 'replace', arc, newarc, hub)
    run(os.path.join(T, 'ttdat.py'), 'verify', newarc, hub)
    info = {'orig_size': os.path.getsize(arc), 'out_size': os.path.getsize(newarc), 'out_sha256': sha_file(newarc)}
    json.dump(info, open(os.path.join(out, 'pspdat_info.json'), 'w'), indent=1)

    run(os.path.join(T, 'make_installer_data.py'), '--orig-psp', psp, '--built', out, '--out', os.path.abspath(a.data_out))

    if a.game:
        g = os.path.join(out, 'game')
        shutil.rmtree(g, ignore_errors=True)
        shutil.copytree(psp, g, ignore=shutil.ignore_patterns('pspdat.dat'))
        for src, dst in (('EBOOT.BIN', 'PSP_GAME/SYSDIR/EBOOT.BIN'), ('EBOOT.BIN', 'PSP_GAME/SYSDIR/BOOT.BIN'),
                         ('PARAM.SFO', 'PSP_GAME/PARAM.SFO'), ('pspdat.dat', 'PSP_GAME/USRDIR/pspdat.dat')):
            shutil.copyfile(os.path.join(out, src), os.path.join(g, *dst.split('/')))
        print('game folder:', g)
    print('pspdat.dat sha256', info['out_sha256'])


if __name__ == '__main__':
    main()
