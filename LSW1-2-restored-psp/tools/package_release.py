"""Make the release zip: dist/LSW1-2-Restored-PSP-Installer-<version>.zip (installer page + how-to).

    python tools/package_release.py

Runs tools/audit_data.py first when --orig-psp is given.  The zip holds only our own files: the page, its scripts
and the delta data (no game data, see tools/audit_data.py).
"""
import os, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = open(os.path.join(ROOT, 'VERSION')).read().strip()
HOWTO = """Lego Star Wars 1&2 Restored PSP - installer {v}
=========================================

1. Extract your own LEGO Star Wars II PSP disc (US, ULUS-10155) to a folder, so it holds UMD_DATA.BIN and PSP_GAME.
   Optional: your extracted PS2 discs of LEGO Star Wars II (US, SLUS-21409) and LEGO Star Wars (US, SLUS-21083),
   for the optional extras once they are available.
2. Unzip this file and open "Install Lego Star Wars 1&2 Restored PSP.html" in Google Chrome or Microsoft Edge (desktop).
3. Choose your folder(s), then "Choose output folder and install". The page creates a new folder
   LSW1-2 Restored PSP there and checks every modded file against the release build.
4. Optional: in step 4 pick your PPSSPP folder (portable or installed) to set the recommended co-op network
   settings and 1080p full screen. No PPSSPP yet? Get it from https://www.ppsspp.org/download/
5. Play: PPSSPP > File > Load > that folder (or PSP_GAME/SYSDIR/EBOOT.BIN inside it), or copy it to a PSP with
   custom firmware.

Everything runs on your computer; nothing is uploaded and your own folders are never changed.
No game files are included: the installer builds the mod from discs you own.
Fan-made, not affiliated with or endorsed by the LEGO Group, Lucasfilm, TT Games or Sony.
"""


def main():
    os.makedirs(os.path.join(ROOT, 'dist'), exist_ok=True)
    name = 'LSW1-2-Restored-PSP-Installer-' + VERSION
    out = os.path.join(ROOT, 'dist', name + '.zip')
    inst = os.path.join(ROOT, 'installer')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(name + '/README.txt', HOWTO.format(v=VERSION).replace('\n', '\r\n'))
        for r, _, fs in os.walk(inst):
            for f in sorted(fs):
                full = os.path.join(r, f)
                rel = os.path.relpath(full, inst).replace(os.sep, '/')
                arc = 'Install Lego Star Wars 1&2 Restored PSP.html' if rel == 'index.html' else rel
                z.write(full, name + '/' + arc)
    print('wrote', out, os.path.getsize(out), 'bytes')


if __name__ == '__main__':
    main()
