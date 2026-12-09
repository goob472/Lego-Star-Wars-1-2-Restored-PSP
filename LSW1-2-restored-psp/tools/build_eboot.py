"""Build the modded EBOOT.BIN (= BOOT.BIN) from your own original LSW2 PSP BOOT.BIN and the sources in src/.

    python tools/build_eboot.py --boot PATH/TO/PSP_GAME/SYSDIR/BOOT.BIN [--out build/eboot] [--debug]

Same steps as the original build script (work/bh_src/build_bh.sh):
  1. tools/inject.py  - compile src/bh + src/net C code with zig 0.17.1 and hook it into a new segment
  2. tools/apply_msfix.py, tools/apply_power.py, src/net/net_patch.py, src/net/net_delay.py - word patches
Writes OUT/BOOT.BIN and OUT/EBOOT.BIN (identical).  --debug adds -DBH_DEBUG and hooks_debug.txt (test builds only).
The input BOOT.BIN must be the original US v1.01 file (ULUS10155), sha256 605e3c2c...0300; it is only read.
"""
import argparse, hashlib, os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BH = os.path.join(ROOT, 'src', 'bh')
NET = os.path.join(ROOT, 'src', 'net')
ORIG_BOOT_SHA = '605e3c2c22d7b81f1a20c5f0902c5b96265c8892f74df79540ec8db3a0690300'

SOURCES = [os.path.join(BH, f) for f in (
    'bh_core.c', 'bh_coexist.c', 'bh_flow.c', 'bh_winlose.c', 'bh_gates.c', 'bh_hud.c', 'bh_chars.c', 'bh_menu.c',
    'bh_sitters.c', 'bh_crowd.c', 'bh_power.c', 'bh_power_stubs.S', 'bh_audiofix.c', 'bh_skipintro.c')] + \
    [os.path.join(NET, f) for f in ('net_fix.c', 'net_delay.c', 'net_smooth.c')]
HOOKS = [os.path.join(BH, 'hooks_all.txt')] + [os.path.join(NET, f) for f in ('hooks_net.txt', 'hooks_delay.txt', 'hooks_smooth.txt')]
KINDS = ('hook', 'jal', 'wrap', 'word', 'replace')


def hook_args(files):
    out = []
    for fn in files:
        for ln in open(fn):
            p = ln.split()
            if len(p) >= 3 and p[0] in KINDS:
                out += ['--' + p[0], '%s=%s' % (p[1], p[2])]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--boot', required=True, help='original PSP_GAME/SYSDIR/BOOT.BIN (read only)')
    ap.add_argument('--out', default=os.path.join(ROOT, 'build', 'eboot'))
    ap.add_argument('--debug', action='store_true', help='test build: -DBH_DEBUG + hooks_debug.txt')
    a = ap.parse_args()
    sha = hashlib.sha256(open(a.boot, 'rb').read()).hexdigest()
    if sha != ORIG_BOOT_SHA:
        sys.exit('BOOT.BIN is not the original US v1.01 file (sha256 %s)' % sha)
    os.makedirs(a.out, exist_ok=True)
    work_in = os.path.join(a.out, 'in')
    os.makedirs(work_in, exist_ok=True)
    src_copy = os.path.join(work_in, 'BOOT.BIN')
    shutil.copyfile(a.boot, src_copy)
    hooks = HOOKS + ([os.path.join(BH, 'hooks_debug.txt')] if a.debug else [])
    env = dict(os.environ)
    if a.debug:
        env['BH_EXTRA_CFLAGS'] = (env.get('BH_EXTRA_CFLAGS', '') + ' -DBH_DEBUG').strip()
    py = sys.executable
    cmd = [py, os.path.join(ROOT, 'tools', 'inject.py'), '--in', src_copy]
    for s in SOURCES:
        cmd += ['--src', s]
    cmd += ['-I', BH, '--syms', os.path.join(BH, 'game_syms_all.txt')] + hook_args(hooks) + ['--out', a.out]
    subprocess.check_call(cmd, env=env)
    files = [os.path.join(a.out, 'BOOT.BIN'), os.path.join(a.out, 'EBOOT.BIN')]
    for tool in (os.path.join(ROOT, 'tools', 'apply_msfix.py'), os.path.join(ROOT, 'tools', 'apply_power.py'),
                 os.path.join(NET, 'net_patch.py'), os.path.join(NET, 'net_delay.py')):
        subprocess.check_call([py, tool] + files)
    for f in files:
        print('%s  %s' % (hashlib.sha256(open(f, 'rb').read()).hexdigest(), f))


if __name__ == '__main__':
    main()
