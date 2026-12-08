"""One-shot build of the LSW1-on-LSW2 data port.

usage: build_lsw1.py [--skip-chars] [--skip-levels] [out.dat]
  1. install_lsw1_native.py   -> build/lsw1native (character models/anims/registry)
  2. charslots.py             -> build/eboot_lsw1.bin (+ names/portraits text in build/lsw1text)
  0. cutaudio.py             -> build/cutaudio (LSW1 cutscene audio as ATRAC3plus)
  3. install_lsw1_levels.py   -> build/lsw1levels (areas, cutscenes at LSW2 level/area paths) + EBOOT level-table patch
  4. pack.py                  -> out.dat (default build/lsw1_port.dat) from all pair lists
Copies the EBOOT to build/textest/PSP_GAME/SYSDIR/EBOOT.BIN (the emulator test tree).
"""
import sys, os, subprocess, shutil
PY = sys.executable
T = os.path.dirname(os.path.abspath(__file__))


def run(*a):
    print('>>', ' '.join(a), flush=True)
    subprocess.check_call([PY] + list(a))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    out = args[0] if args else 'build/lsw1_port.dat'
    if '--skip-audio' not in sys.argv:
        run(os.path.join(T, 'cutaudio.py'))
    if '--skip-chars' not in sys.argv:
        run(os.path.join(T, 'install_lsw1_native.py'))
        run(os.path.join(T, 'charslots.py'), 'work/lsw2_psp_boot.bin', 'build/eboot_lsw1.bin')
    lists = ['build/lsw1native/pairs.txt', 'build/lsw1text/pairs.txt']
    eboot = 'build/eboot_lsw1.bin'
    # no os.path.exists check on the script: in the packaged Setup the tools are bundled modules, not .py files
    if '--skip-levels' not in sys.argv:
        run(os.path.join(T, 'install_lsw1_levels.py'), eboot, 'build/eboot_lsw1_levels.bin')
        lists.append('build/lsw1levels/pairs.txt'); eboot = 'build/eboot_lsw1_levels.bin'
    run(os.path.join(T, 'pack.py'), out, *['@' + l for l in lists if os.path.exists(l)])
    dst = 'build/textest/PSP_GAME/SYSDIR/EBOOT.BIN'
    if os.path.isdir(os.path.dirname(dst)):
        shutil.copyfile(eboot, dst); print('EBOOT ->', dst)
        install_disc_files('build/textest/PSP_GAME/USRDIR')


def install_disc_files(usrdir):
    """Files that live on the disc outside pspdat.dat (cutscene audio streams)."""
    n = 0
    for l in open('build/lsw1levels/audio_files.txt') if os.path.exists('build/lsw1levels/audio_files.txt') else []:
        k, _, v = l.strip().partition('=')
        if not k: continue
        d = os.path.join(usrdir, k); os.makedirs(os.path.dirname(d), exist_ok=True)
        # Windows keeps an existing file's name case on overwrite: remove first so the ISO gets the listed case
        if os.path.exists(d): os.remove(d)
        shutil.copyfile(v, d); n += 1
    # runtime code module loaded by the EBOOT start-up hook (install_lsw1_levels.prx_loader); build: make -C prx (pspsdk)
    if os.path.exists('prx/lsw1.prx'):
        shutil.copyfile('prx/lsw1.prx', os.path.join(usrdir, 'lsw1.prx')); n += 1
    print('disc files ->', usrdir, n)


if __name__ == '__main__':
    main()
