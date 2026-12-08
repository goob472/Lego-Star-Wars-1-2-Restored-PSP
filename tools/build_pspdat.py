r"""build_pspdat.py - build work\inject\out_dat\pspdat.dat from the ORIGINAL archive + work\hubmod\ edits.

  python tools\build_pspdat.py [--src ARCHIVE] [--mods DIR] [--out FILE]

Runs `ttdat.py replace` (original archive is only read) then `ttdat.py verify`, and finally verifies that
every file under the mods dir reads back byte-identical from the new archive.
Never touches 'LEGO Star Wars II - PSP' or PSP_UNPACKED_BACKUP (read only).
"""
import argparse, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TT = os.path.join(ROOT, "tools", "ttdat.py")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(ROOT, "LEGO Star Wars II - PSP", "PSP_GAME", "USRDIR", "pspdat.dat"))
    ap.add_argument("--mods", default=os.path.join(ROOT, "work", "hubmod"))
    ap.add_argument("--out", default=os.path.join(ROOT, "work", "inject", "out_dat", "pspdat.dat"))
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    py = sys.executable
    subprocess.check_call([py, TT, "replace", a.src, a.out, a.mods])
    subprocess.check_call([py, TT, "verify", a.out, a.mods])
    print("OK:", a.out)


if __name__ == "__main__":
    main()
