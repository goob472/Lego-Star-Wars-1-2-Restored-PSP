"""Make the modded Cantina (hub) files from the ORIGINAL ones in your own pspdat.dat.

    python tools/hubmod.py ORIG_DIR OUT_DIR

ORIG_DIR holds the original files at their archive paths (e.g. from `python tools/ttdat.py extract pspdat.dat X levels/map/map/`):
  levels/map/map/map.ter, levels/map/map/ai/script.txt
OUT_DIR receives the three modded files:
  levels/map/map/map.ter           two bytes 1 -> 0 at the Bounty Hunter room table (seat fix for Han Solo / Greedo)
  levels/map/map/ai/script.txt     adds "waitress" to the hub's script list
  levels/map/map/ai/waitress.scp   our sitter script (src/hubmod/levels/map/map/ai/waitress.scp), replacing the unused
                                   PS2 waitress script (see src/bh/bh_sitters.c)
"""
import os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TER = 'levels/map/map/map.ter'
SCRIPT = 'levels/map/map/ai/script.txt'
WAITRESS = 'levels/map/map/ai/waitress.scp'
TER_EDITS = [(439164, 1, 0), (439216, 1, 0)]     # (offset, old, new)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out = sys.argv[1], sys.argv[2]

    def rd(p):
        return open(os.path.join(src, *p.split('/')), 'rb').read()

    def wr(p, data):
        dst = os.path.join(out, *p.split('/'))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data)

    ter = bytearray(rd(TER))
    for off, old, new in TER_EDITS:
        if ter[off] not in (old, new):
            sys.exit('map.ter: unexpected byte %d at %d (not the original file?)' % (ter[off], off))
        ter[off] = new
    wr(TER, bytes(ter))

    s = rd(SCRIPT)
    if b'waitress' not in [x.strip() for x in s.split(b'\n')]:
        s = s + b'\r\nwaitress'
    wr(SCRIPT, s)

    wr(WAITRESS, open(os.path.join(ROOT, 'src', 'hubmod', *WAITRESS.split('/')), 'rb').read())
    print('hub files written to', out)


if __name__ == '__main__':
    main()
