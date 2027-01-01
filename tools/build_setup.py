r"""Package the Windows Setup (tools/setup_app.py + tools/full_build.py) with PyInstaller.

    tools\venv\Scripts\python.exe tools\build_setup.py          -> dist\LSW1-2-Restored-PSP-Setup-windows\Setup.exe (+ zip)

One-folder build: Setup.exe starts itself again for every build script and multiprocessing worker, and a one-folder
app starts those without unpacking. Bundled:
  code/   our build scripts, laid out like the project (full_build.CODE + CODE_FILES + the installer repo's delta/ttdat
          and its LSW2 mod data installer/data/main.js) and tools/release_data (EBOOT delta)
  the window's library: Qt through PySide6 (LGPL 3; pip install PySide6-Essentials==6.12.1), the same on Windows and macOS
  bin/    ffmpeg.exe (GPL; LICENSE + SOURCE.txt) and atracdenc.exe (LGPL-2.1; LICENSE) for the LSW1 audio, and lswfast (ours:
          the converters' slow loops in C, tools/fastlib)
On a Mac the same command builds dist/LSW1-2-Restored-PSP-Setup-macOS/Setup.app (+ zip); use tools/mac/build_setup_mac.sh, which prepares
everything. bin/ then holds vag2wav (ours, replaces FFmpeg for the audio), atracdenc and a small FFmpeg (LGPL; for the XMB
background and LSW1's start movie), all from tools/mac/build_tools.sh.
  licenses/  the legal and licence texts (tools/setup_legal.py), also shown by the window
No game data: tools/release_data and main.js hold only our code/bytes (audited by make_release_data.py/audit_data.py).
"""
import os, shutil, subprocess, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import full_build as FB                              # noqa: E402
import setup_legal                                         # noqa: E402

MAC = sys.platform == 'darwin'
DIST = os.path.join(PROJ, 'dist'); NAME = 'LSW1-2-Restored-PSP-Setup' + ('-macOS' if MAC else '-windows')
STAGE = os.path.join(PROJ, 'build_setup', 'stage')
FFMPEG_DIR = os.path.join(PROJ, 'tools', 'downloads', 'ffmpeg', 'ffmpeg-n9.1-latest-win64-gpl-9.1')
FFMPEG_SOURCE = ('ffmpeg.exe is an unmodified FFmpeg 9.1 build (BtbN/FFmpeg-Builds, "n9.1-latest-win64-gpl-9.1"), GPL.\n'
                 'Source: https://github.com/FFmpeg/FFmpeg (tag n9.1) and the build scripts at https://github.com/BtbN/FFmpeg-Builds\n')
ATRAC = os.path.join(PROJ, 'tools', 'atracdenc_build')


def stage():
    shutil.rmtree(STAGE, ignore_errors=True)
    code = os.path.join(STAGE, 'code'); FB.copy_code(code)
    for rel in ['tools/full_build.py', 'tools/setup_app.py', 'tools/compare_trees.py', 'tools/mkiso.py',
                                'tools/discimg.py', 'tools/discid.py', 'tools/setup_ui.py', 'tools/setup_legal.py',
                                'LSW1-2-restored-psp/tools/delta.py', 'LSW1-2-restored-psp/tools/ttdat.py',
                                'LSW1-2-restored-psp/installer/data/main.js']:
        d = os.path.join(code, rel); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(os.path.join(PROJ, rel), d)
    if subprocess.run([sys.executable, os.path.join(HERE, 'make_lifts.py'), '--check']).returncode: raise SystemExit('tools/release_data/lifts is out of date: run tools/make_lifts.py')
    roots = [r for r in os.environ.get('LIFTS_ROOTS', '').split(os.pathsep) if r]     # the same for LSW1's other releases (#185): the 'root' folders of builds made from them
    for r in roots:
        if subprocess.run([sys.executable, os.path.join(HERE, 'make_lifts.py'), '--check', '--root', r]).returncode: raise SystemExit('tools/release_data/lifts is out of date for %s: run tools/make_lifts.py --root' % r)
    import make_lifts; gone = sorted({x for x in make_lifts.SUFFIX.values() if x} - {make_lifts.release(r) for r in roots})
    if gone: print('NOTE: the depth lifts of LSW1\'s other releases were not all checked, not those of %s: LIFTS_ROOTS (SETUP.md)' % ', '.join(gone))
    shutil.copytree(os.path.join(HERE, 'release_data'), os.path.join(code, 'tools', 'release_data'), dirs_exist_ok=True)      # copy_code() has put the depth lifts there
    b = os.path.join(STAGE, 'bin'); os.makedirs(b)
    os.environ.pop('LSW_FASTLIB', None)           # the one that goes into the package is made and checked here
    FB.check_release_data()                       # the program that Setup installs is made from this source,
    r = subprocess.run([sys.executable, '-B', '-c', 'import full_build as F; F.check_release_data()'], cwd=os.path.join(code, 'tools'),      # -B: no .pyc files in the package
                       env=dict(os.environ, PYTHONPATH=os.path.join(code, 'tools')), capture_output=True, text=True)
    if r.returncode: raise SystemExit('the packaged Setup would refuse its own program: ' + r.stderr[-800:])      # and so says the code in the package
    enc = os.path.join(PROJ, 'build_setup', 'mac', 'bin', 'atracdenc') if MAC else os.path.join(ATRAC, 'build', 'atracdenc.exe')
    subprocess.run([sys.executable, os.path.join(HERE, 'check_same_82.py'), enc], check=True)      # and the encoder that goes into it: the same sound on every system
    if not FB.fastlib(): raise SystemExit('tools/fastlib was not built: the package would take hours for a build')
    if MAC:                                       # the programs themselves: --add-binary in main(), so that they are signed as code
        shutil.copy2(os.path.join(HERE, 'mac', 'vag2wav.c'), os.path.join(b, 'vag2wav-SOURCE.c'))
        for n in ('ffmpeg-LICENSE.txt', 'ffmpeg-SOURCE.txt'): shutil.copy2(os.path.join(PROJ, 'build_setup', 'mac', 'bin', n), b)
    else:
        shutil.copy2(os.path.join(FFMPEG_DIR, 'bin', 'ffmpeg.exe'), b)
        shutil.copy2(os.path.join(FFMPEG_DIR, 'LICENSE.txt'), os.path.join(b, 'ffmpeg-LICENSE.txt'))
        open(os.path.join(b, 'ffmpeg-SOURCE.txt'), 'w').write(FFMPEG_SOURCE)
        shutil.copy2(os.path.join(ATRAC, 'build', 'atracdenc.exe'), b)
        shutil.copy2(os.path.join(HERE, 'fastlib', 'build', FB.FASTLIB), b)
    setup_legal.write(os.path.join(STAGE, 'licenses'))
    shutil.copy2(os.path.join(ATRAC, 'LICENSE'), os.path.join(b, 'atracdenc-LICENSE.txt'))
    if os.path.isfile(os.path.join(ATRAC, 'README.md')): shutil.copy2(os.path.join(ATRAC, 'README.md'), os.path.join(b, 'atracdenc-README.md'))
    only_tracked(code)
    check_clean(STAGE)
    return code, b


def only_tracked(code):
    """Every bundled code file must be a file of the repository: a working checkout can hold git-ignored files that
    were generated from a disc (work/lsw1_levels/src/lsw1_vehicle_fsp.h) or left over, and those must never ship."""
    tracked = set(subprocess.run(['git', 'ls-files', '-z'], capture_output=True, cwd=PROJ, check=True).stdout.decode('utf-8').split('\0'))
    extra = []
    for dp, dn, fn in os.walk(code):
        for n in fn:
            rel = os.path.relpath(os.path.join(dp, n), code).replace(os.sep, '/')
            if rel not in tracked: extra.append(rel)
    if extra: raise SystemExit('package holds files the repository does not track (build from a clean clone):' + chr(10)
                               + chr(10).join(sorted(extra)[:50]))


GAME_EXT = ('.ter', '.psc', '.phg', '.gsc', '.ghg', '.vag', '.at3', '.pss', '.fpk', '.cut', '.ani', '.bsa', '.ai2', '.cns', '.scp', '.sfx',
            '.par', '.ptl', '.rtl', '.dat', '.iso', '.elf', '.prx', '.bin')
OWN_FILES = ('work/hubmod/levels/map/map/ai/hubpark.scp',)   # our own files that look like game files (in the repository)


def check_clean(top):
    """Stop before anything private or copyrighted gets into the package: game file types, unpacked game folders, logs, and the
    builder's own name / e-mail / home folder in any file."""
    git = lambda k: subprocess.run(['git', 'config', k], capture_output=True, text=True, cwd=PROJ).stdout.strip().lower()
    home = os.path.expanduser('~').lower()
    words = [w.encode() for w in (git('user.name'), git('user.email'), home, home.replace(chr(92), '/')) if len(w) > 3]; bad = []
    for dp, dn, fn in os.walk(top):
        for n in fn:
            p = os.path.join(dp, n); d = open(p, 'rb').read().lower()
            own = os.path.relpath(p, top).replace(os.sep, '/').endswith(OWN_FILES)
            if not own and (n.lower().endswith(GAME_EXT + ('.log', '.old')) or (os.sep + 'levels' + os.sep + 'map' + os.sep) in p):
                bad.append('file type: ' + p)
            bad += ['private text in ' + p for w in words if w in d]
    if bad: raise SystemExit('package not clean:' + chr(10) + chr(10).join(sorted(set(bad))))


def main():
    code, b = stage()
    sep = os.pathsep; mac = os.path.join(PROJ, 'build_setup', 'mac', 'bin')
    cmd = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed', '--name', 'Setup',
           '--distpath', os.path.join(DIST, NAME), '--workpath', os.path.join(PROJ, 'build_setup', 'pyi'),
           '--specpath', os.path.join(PROJ, 'build_setup'),
           '--add-data', code + sep + 'code', '--add-data', b + sep + 'bin',
           '--add-data', os.path.join(STAGE, 'licenses') + sep + 'licenses',
           '--hidden-import', 'numpy', '--hidden-import', 'PIL.Image', '--hidden-import', 'mkiso', '--hidden-import', 'discimg', '--hidden-import', 'discid', '--hidden-import', 'prxlayout', '--hidden-import', 'pspelf', '--hidden-import', 'setup_ui', '--hidden-import', 'setup_legal', '--hidden-import', 'lzma', '--collect-submodules', 'numpy',
           '--exclude-module', 'setuptools', '--exclude-module', 'tkinter',                                                                 # the window is Qt (tools/setup_ui.py)
           '--paths', os.path.join(code, 'LSW1-PSP', 'tools'), '--paths', os.path.join(code, 'tools'),   # LSW1-PSP first: full_build needs ITS ttdat (class TTDat); tools/ttdat.py is the installer repo's script, run as a file
           ] + (['--osx-bundle-identifier', 'io.github.lsw12-restored-psp.setup', '--add-binary', os.path.join(mac, 'vag2wav') + sep + 'bin',
                 '--add-binary', os.path.join(mac, 'atracdenc') + sep + 'bin',
                 '--add-binary', os.path.join(mac, 'ffmpeg') + sep + 'bin',
                 '--add-binary', os.path.join(HERE, 'fastlib', 'build', FB.FASTLIB) + sep + 'bin'] if MAC else []) \
        + (['--hidden-import', 'compression.zstd'] if sys.version_info >= (3, 14) else []) \
        + [os.path.join(HERE, 'setup_app.py')]                       # discimg's CHD codecs: lzma, zstd (#19)
    print(' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    out = os.path.join(DIST, NAME)
    shutil.copy2(os.path.join(PROJ, 'LICENSE'), os.path.join(out, 'LICENSE.txt'))       # the project's own (MIT)
    with open(os.path.join(out, 'THIRD-PARTY.txt'), 'w') as f:
        f.write('Setup includes these programs and libraries, each under its own licence. The licences, with where to get the source\n'
                'code, are in Setup (Legal and licenses, at the bottom left) and in the folder %s.\n\n'
                % ('Setup.app/Contents/Resources/licenses' if MAC else 'Setup/_internal/licenses')
                + ''.join('%s: %s\n' % e[:2] for e in setup_legal.entries()[1:]))
    for dp, dn, fn in os.walk(out):                       # Windows: Qt's fallback for OpenGL and Direct3D, which this window does not use
        for n in fn:
            if n.lower() in ('opengl32sw.dll', 'd3dcompiler_47.dll'): os.remove(os.path.join(dp, n))
    z = out + '.zip'
    if MAC:                                       # ditto keeps the links and rights inside Setup.app (zipfile would not)
        shutil.rmtree(os.path.join(out, 'Setup'), ignore_errors=True)        # PyInstaller's bare folder next to the .app
        subprocess.run(['codesign', '--verify', '--deep', '--strict', os.path.join(out, 'Setup.app')], check=True)
        if os.path.exists(z): os.remove(z)
        subprocess.run(['ditto', '-c', '-k', '--keepParent', out, z], check=True)
        print('built %s and %s (%.1f MB)' % (out, z, os.path.getsize(z) / 2 ** 20)); return
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for dp, dn, fn in os.walk(out):
            for n in fn:
                p = os.path.join(dp, n); zf.write(p, os.path.relpath(p, DIST))
    print('built %s and %s (%.1f MB)' % (out, z, os.path.getsize(z) / 2 ** 20))


if __name__ == '__main__':
    main()
