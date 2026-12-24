"""The legal and licence texts of the Setup: one list for the window's "Legal and licenses", the package and its notice.

build_setup.py writes them into the package (write()); the window reads them there (load()) or, run from the source,
gathers them itself. A new program or library in the Setup needs its entry here; build_setup.py stops if a text is missing.
"""
import glob
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__)); PROJ = os.path.dirname(HERE)
ABOUT = '''AN UNOFFICIAL FAN PROJECT
This project is made by fans and is free of charge. It is not affiliated with, sponsored by, approved by or endorsed by Traveller's Tales, TT Games, the LEGO Group, Lucasfilm, LucasArts, Disney, Warner Bros., Eidos, Giant Interactive Entertainment, Sony or any other company connected with the original games.

THE ORIGINAL GAMES AND THEIR COPYRIGHT HOLDERS
LEGO Star Wars: The Video Game (2005) and LEGO Star Wars II: The Original Trilogy (2006) were developed by Traveller's Tales. The first was published by Eidos with Giant Interactive Entertainment, the second by LucasArts and TT Games Publishing.

Star Wars, LucasArts and all related characters, names and images are the property of Lucasfilm Ltd. © and ™ Lucasfilm Ltd. All rights reserved. The original Star Wars music was composed by John Williams and belongs to its respective rights holders.

LEGO, the LEGO logo and the Minifigure are trademarks and copyrights of the LEGO Group. © The LEGO Group.

PlayStation, PS2 and PSP are trademarks of Sony Interactive Entertainment Inc.

The code, art, sound, music, text and all other content of the two games belong to their copyright holders. This project claims no rights in any of it. Names and trademarks are used only to say which games this project works with.

WHAT SETUP CONTAINS
Setup contains no game files and downloads none. It reads your own discs and makes the modified game from them on your computer. It does not change the discs or disc images.

WHAT YOU MAY DO WITH THE GAME IT MAKES
Use only discs that you own. The finished game holds copyrighted content from them, so it is for your own use: do not share, upload or sell it. The rules for copying and modifying games you own differ between countries, and following them is up to you. Nothing here gives you permission from the copyright holders.

THIS PROJECT'S OWN CODE
The license below covers only the code and documentation written for this project, not the games and not the programs and libraries listed on the left, which have their own licenses. Conversion tools and other parts of the LSW1 port come from LSW1-PSP by Wheels56 (https://github.com/Wheels56/LSW1-PSP), whose author agreed to share code between the projects under the same license.
'''


def _read(*parts):
    with open(os.path.join(*parts), encoding='utf-8', errors='replace') as f: return f.read().strip()


def _notices(top, rel):
    """The copyright notice at the head of a source file: its comments before the first line of code."""
    out = re.findall(r'/\*.*?\*/', _read(top, *rel.split('/')), re.S); out = [c for c in out if 'opyright' in c]
    if not out: raise OSError('%s: no notice' % rel)
    return os.path.basename(rel) + '\n' + '\n'.join(out)


def _qt_version(v, lic):
    """v, after checking that the notices of the code inside Qt are for that version."""
    if not _read(lic, 'qt-third-party.txt').startswith('Qt %s ' % v): raise OSError('run tools/licenses/make_qt_notices.py %s' % v)
    return v


def _dist(name):
    """The licence files that came with an installed Python package."""
    from importlib.metadata import files
    ps = sorted(str(f.locate()) for f in files(name) or [] if '.dist-info' in str(f) and os.path.basename(str(f)).upper().startswith(('LICENSE', 'COPYING')))
    if not ps: raise OSError('%s: no licence file' % name)
    return '\n\n'.join(_read(p) for p in ps)


def entries(mac=sys.platform == 'darwin'):
    """[(name, licence, function that returns the text)], in the order shown."""
    lic = os.path.join(HERE, 'licenses'); atrac = os.path.join(HERE, 'atracdenc_build')
    from importlib.metadata import version


    def qt(): return ('The Setup window uses Qt and PySide6 %s, unmodified, under the GNU Lesser General Public License, version 3. They are separate library files '
                      'in the folder PySide6 inside Setup, and you may replace them with your own versions.\n\nSource code:\n'
                      'https://download.qt.io/official_releases/QtForPython/\nhttps://download.qt.io/official_releases/qt/\n\n%s\n\n\n%s\n\n\n%s'
                      % (_qt_version(version('PySide6-Essentials'), lic), _read(lic, 'lgpl-3.0.txt'), _read(lic, 'gpl-3.0.txt'), _read(lic, 'qt-third-party.txt')))

    def ffmpeg():
        if mac: b = os.path.join(PROJ, 'build_setup', 'mac', 'bin'); return 'Setup runs FFmpeg as a separate program.\n\n%s\n\n\n%s' % (_read(b, 'ffmpeg-SOURCE.txt'), _read(b, 'ffmpeg-LICENSE.txt'))
        from build_setup import FFMPEG_DIR, FFMPEG_SOURCE
        return 'Setup runs FFmpeg as a separate program.\n\n%s\n\n%s' % (FFMPEG_SOURCE, _read(FFMPEG_DIR, 'LICENSE.txt'))

    def atracdenc(): return ('Setup runs atracdenc as a separate program. It is version 0.2.3 with small changes made by this project.\n\nThe complete changed source code comes '
                             'with Setup: atracdenc-source.zip, in the folder licenses inside Setup.\n'
                             'Original: https://github.com/dcherednik/atracdenc\n\n%s\n\n\nParts of atracdenc with their own notice:\n\n%s'
                             % (_read(atrac, 'LICENSE'), 'libgha\n' + _read(atrac, 'src', 'lib', 'libgha', 'LICENSE') + '\n\n' + '\n\n'.join(_notices(atrac, p) for p in ('src/lib/fft/kissfft_impl/kiss_fft.c', 'src/lib/detmath/detmath.c', 'src/platform/win/getopt/getopt.h'))))
    return [('About this project', 'MIT', lambda: ABOUT + '\n' + _read(PROJ, 'LICENSE')),
            ('Qt and PySide6', 'LGPL 3', qt),
            ('FFmpeg', 'LGPL 2.1' if mac else 'GPL 3', ffmpeg),
            ('atracdenc', 'LGPL 2.1', atracdenc),
            ('PPSSPP table', 'GPL 2', lambda: 'The script tools/allegrex_check.py in Setup has a table of processor instructions derived from PPSSPP (https://www.ppsspp.org, '
             'Copyright (c) the PPSSPP Project). That script is under the GNU General Public License, version 2 or later. Its source is the script itself, in the folder code '
             'inside Setup. PPSSPP itself is not part of Setup.\n\n' + _read(lic, 'gpl-2.0.txt')),
            ('Python', 'PSF', lambda: 'Python, with the libraries inside it (OpenSSL, zlib, expat, libffi, libmpdec and others).\n\n' + _read(lic, 'python-3.14.rst')
             + ('' if mac else '\n\n\n' + _read(sys.base_prefix, 'LICENSE.txt'))),       # python.org's for Windows: also the Microsoft runtime, bzip2 ...
            ('NumPy', 'BSD', lambda: _dist('numpy')),
            ('Pillow', 'MIT-CMU', lambda: 'Pillow, with the image libraries inside it.\n\n' + _dist('pillow')),
            ('Zstandard', 'BSD', lambda: _read(lic, 'zstd.txt')),
            ('PyInstaller', 'GPL 2, exception', lambda: 'The program that starts Setup comes from PyInstaller, whose license has an exception for that use.\n\n' + _dist('pyinstaller'))]


def write(folder):
    """The package's licence files, one per entry: 'NN name (licence).txt', and the source of our changed atracdenc."""
    os.makedirs(folder)
    src = subprocess.run(['git', 'ls-files', '-z', 'tools/atracdenc_build', 'tools/mac/build_tools.sh'], capture_output=True, cwd=PROJ, check=True).stdout.decode('utf-8').split('\0')
    with zipfile.ZipFile(os.path.join(folder, 'atracdenc-source.zip'), 'w', zipfile.ZIP_DEFLATED) as z:
        for rel in filter(None, src): z.write(os.path.join(PROJ, *rel.split('/')), rel[len('tools/'):])
    for i, (name, lic, text) in enumerate(entries()):
        with open(os.path.join(folder, '%02d %s (%s).txt' % (i, name, lic)), 'w', encoding='utf-8') as f: f.write(text() + '\n')


def load():
    """[(name, licence, text)] from the package, or gathered when run from the source (a text that is not there says so)."""
    d = os.path.join(getattr(sys, '_MEIPASS', ''), 'licenses'); out = []
    if getattr(sys, 'frozen', False):
        for p in sorted(glob.glob(os.path.join(glob.escape(d), '*.txt'))):
            name, lic = os.path.basename(p)[3:-5].split(' (', 1); out.append((name, lic, _read(p)))
        return out
    for name, lic, text in entries():
        try: out.append((name, lic, text()))
        except (OSError, ImportError) as e: out.append((name, lic, 'This text is added when the Setup is packaged (%s).' % e))
    return out
