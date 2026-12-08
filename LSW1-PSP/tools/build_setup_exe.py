"""Package the player Setup (tools/setup_main.py) with PyInstaller -> build/setup_exe/LSW1-PSP-Setup/ and a zip.

    python tools/build_setup_exe.py            (needs: pip install pyinstaller pillow)

One-folder build (Setup.exe + _internal): Setup.exe starts itself again for every build tool and multiprocessing
worker, and a one-folder app starts those without unpacking. Bundled: the build tools (as modules), prx/lsw1.prx
(build it first: make -C prx), assets/xmb, and the patched atracdenc (ext/atracdenc, LGPL-2.1) with its MSVC
runtime DLLs, its license and our patch. No game data."""
import glob
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(ROOT, 'tools')
OUT = os.path.join(ROOT, 'build', 'setup_exe')
NAME = 'LSW1-PSP-Setup'
SKIP = ('pp', 'build_geomtest', 'build_hub', 'build_textest', 'build_setup_exe', 'test', 'runtest', 'setup_main',
        'area_sweep', 'winshot', 'ramdump', 'zfight', 'abtest')


def main():
    sys.path.insert(0, T)
    import lsw1_setup
    prx = os.path.join(ROOT, 'prx', 'lsw1.prx')
    enc_dir = os.path.join(ROOT, 'ext', 'atracdenc')
    enc = os.path.join(enc_dir, 'build', 'src', 'atracdenc.exe')
    for f in (prx, enc):
        if not os.path.isfile(f): sys.exit('missing %s' % f)

    stage = os.path.join(OUT, 'stage'); shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(os.path.join(stage, 'bin'))
    shutil.copy(enc, os.path.join(stage, 'bin'))
    sysdir = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32')
    for dll in ('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll'):   # Visual C++ redistributable files
        shutil.copy(os.path.join(sysdir, dll), os.path.join(stage, 'bin'))
    shutil.copy(os.path.join(enc_dir, 'LICENSE'), os.path.join(stage, 'bin', 'atracdenc-LICENSE.txt'))
    diff = subprocess.run(['git', '-C', enc_dir, 'diff'], capture_output=True, text=True).stdout
    upstream = subprocess.run(['git', '-C', enc_dir, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    open(os.path.join(stage, 'bin', 'atracdenc-SOURCE.txt'), 'w').write(
        'atracdenc: https://github.com/dcherednik/atracdenc (LGPL-2.1), commit %s, with this change:\n\n%s'
        % (upstream, diff))

    mods = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(T, '*.py'))
                  if not os.path.basename(p).startswith(SKIP))
    sep = os.pathsep
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--onedir',
           '--name', 'Setup', '--distpath', os.path.join(OUT, 'dist'), '--workpath', os.path.join(OUT, 'work'),
           '--specpath', OUT, '--paths', T,
           '--add-data', '%s%sprx' % (prx, sep),
           '--add-data', '%s%sassets/xmb' % (os.path.join(ROOT, 'assets', 'xmb'), sep),
           '--add-data', '%s%sbin' % (os.path.join(stage, 'bin'), sep)]
    for m in mods: cmd += ['--hidden-import', m]
    cmd.append(os.path.join(T, 'setup_main.py'))
    subprocess.check_call(cmd)

    app = os.path.join(OUT, NAME); shutil.rmtree(app, ignore_errors=True)
    shutil.copytree(os.path.join(OUT, 'dist', 'Setup'), app)
    shutil.copy(os.path.join(ROOT, 'release', 'SETUP-README.txt'), os.path.join(app, 'README.txt'))
    z = os.path.join(OUT, '%s-%s.zip' % (NAME, lsw1_setup.VERSION))
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for d, _, fs in os.walk(app):
            for f in fs:
                p = os.path.join(d, f); zf.write(p, os.path.join(NAME, os.path.relpath(p, app)))
    print('->', app); print('->', z, os.path.getsize(z))


if __name__ == '__main__':
    main()
