"""List / find splines (SST0 records) in a PSP .psc scene.  usage: splines.py <file.psc> [name substring]
Record = u16 npoints, u16 flags, u32 name offset (NTBL), npoints x 3 f32.  Door splines: first 4 points = trigger plane."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'LSW1-PSP', 'tools'))
import nu20

def splines(psc):
    ch = {t: (p, s) for t, p, s in nu20.chunks(psc)[0]}
    np_, _ = ch['NTBL']; nlen = struct.unpack_from('<I', psc, np_ + 8)[0]; names = psc[np_ + 12:np_ + 12 + nlen]
    sp, _ = ch['SST0']; cnt, dsz = struct.unpack_from('<II', psc, sp + 8); o = sp + 16; out = []
    for _ in range(cnt):
        n, fl, no = struct.unpack_from('<HHI', psc, o)
        name = names[no:names.index(b'\0', no)].decode('latin-1')
        pts = [struct.unpack_from('<3f', psc, o + 8 + 12 * i) for i in range(n)]
        out.append((name, fl, pts)); o += 8 + 12 * n
    return out

def find(path, name):
    for n, fl, pts in splines(open(path, 'rb').read()):
        if n.lower() == name.lower(): return pts
    raise KeyError(name)

if __name__ == '__main__':
    pat = sys.argv[2].lower() if len(sys.argv) > 2 else ''
    for n, fl, pts in splines(open(sys.argv[1], 'rb').read()):
        if pat in n.lower(): print(n, hex(fl), ' '.join('(%.2f,%.2f,%.2f)' % p for p in pts[:8]))
