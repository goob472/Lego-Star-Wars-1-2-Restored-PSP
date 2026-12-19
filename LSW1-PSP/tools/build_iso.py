"""Build the final PSP ISO from the patched disc folder (build/textest, as packed by level_test.ps1 / pack.py).

- PARAM.SFO: DISC_ID and TITLE replaced (same key layout, values fit their max lengths).
- UMD_DATA.BIN: disc id field ("ULUS-10155") replaced.
- ICON0/PIC1 from build/xmb (tools/xmb_art.py, LSW1's logo); SND0.AT3 (LSW2 theme) dropped.
- SYSDIR/BOOT.BIN = SYSDIR/EBOOT.BIN = the patched plain ELF (runs on CFW, e.g. ARK-5).

Written directly as ISO9660 (no pycdlib): PSP discs use exact-case names without the ";1" version suffix
(USRDIR/pspdat.dat, psp_config.txt, audio/, movies/) and the game opens them by those names; an ISO with
"PSPDAT.DAT;1" names crashes at boot. The primary volume descriptor (ids, dates) is copied from the original
LSW2 PSP ISO with only the size / path table / root fields rewritten. Large files are streamed.

build_iso.py [disc folder] [original iso] [out iso]"""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from install_lsw1_levels import DISC_ID

TITLE = 'LEGO Star Wars: The Video Game'
SEC = 2048


def patch_sfo(b, values):
    b = bytearray(b)
    _, _, kt, dt, n = struct.unpack_from('<4sIIII', b)
    for i in range(n):
        ko, fmt, ln, mx, do = struct.unpack_from('<HHIII', b, 20 + 16 * i)
        k = b[kt + ko:b.index(b'\0', kt + ko)].decode()
        if k in values:
            v = values[k].encode('utf-8') + b'\0'
            if len(v) > mx: raise ValueError('%s too long' % k)
            b[dt + do:dt + do + mx] = v + bytes(mx - len(v))
            struct.pack_into('<I', b, 20 + 16 * i + 4, len(v))
    return bytes(b)


both16 = lambda v: struct.pack('<H', v) + struct.pack('>H', v)
both32 = lambda v: struct.pack('<I', v) + struct.pack('>I', v)
secs = lambda n: max(1, (n + SEC - 1) // SEC)


def date7():
    t = time.gmtime(); return bytes([t.tm_year - 1900, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, 0])


def dirrec(name, extent, size, isdir, d, xa=True):
    # the CD-XA field: the PSP's disc driver needs the zeros after the name (tools/mkiso.py, #12)
    r = bytearray(33) + name + (b'\0' if len(name) % 2 == 0 else b'')
    if xa: r += b'\0\0\0\0' + (b'\x8d' if isdir else b'\x0d') + b'\x55XA' + bytes(6)
    r[0] = len(r); r[2:10] = both32(extent); r[10:18] = both32(size); r[18:25] = d
    r[25] = 2 if isdir else 0; r[28:32] = both16(1); r[32] = len(name)
    return bytes(r)


class Node:
    def __init__(s, name, path=None, data=None, children=None):
        s.name, s.path, s.data, s.children = name, path, data, children
        s.extent = 0; s.size = 0

    @property
    def isdir(s): return s.children is not None


def tree(src, overrides):
    def walk(p, name):
        kids = []
        for fn in sorted(os.listdir(p), key=lambda x: x.encode()):
            q = os.path.join(p, fn); rel = os.path.relpath(q, src).replace(os.sep, '/')
            if os.path.isdir(q): kids.append(walk(q, fn.encode()))
            elif rel in overrides:
                o = overrides[rel]
                if o is None: continue                      # dropped
                kids.append(Node(fn.encode(), path=o) if isinstance(o, str) else Node(fn.encode(), data=o))
            else: kids.append(Node(fn.encode(), path=q))
        return Node(name, children=kids)
    return walk(src, b'\0')


def main(src='build/textest', orig='isos/lsw2_psp.iso', out='build/LSW1_PSP.iso'):
    with open(orig, 'rb') as f:
        head = f.read(16 * SEC); pvd = bytearray(f.read(SEC))
    assert pvd[1:6] == b'CD001' and pvd[0] == 1
    sfo = os.path.join(src, 'PSP_GAME', 'PARAM.SFO'); umd = os.path.join(src, 'UMD_DATA.BIN')
    d = bytearray(open(umd, 'rb').read()); i = d.index(b'|')
    d[:i] = (DISC_ID[:4] + '-' + DISC_ID[4:]).encode()[:i].ljust(i, b' ')
    root = tree(src, {'PSP_GAME/PARAM.SFO': patch_sfo(open(sfo, 'rb').read(), {'DISC_ID': DISC_ID, 'TITLE': TITLE}),
                      'UMD_DATA.BIN': bytes(d),
                      'PSP_GAME/SYSDIR/BOOT.BIN': os.path.join(src, 'PSP_GAME', 'SYSDIR', 'EBOOT.BIN'),
                      # XMB: LSW1 logo art (tools/xmb_art.py); LSW2's menu music is dropped
                      'PSP_GAME/ICON0.PNG': 'build/xmb/ICON0.PNG', 'PSP_GAME/PIC1.PNG': 'build/xmb/PIC1.PNG',
                      'PSP_GAME/SND0.AT3': None})
    dt = date7()

    # directories in path-table order (breadth first, parents before children, names sorted)
    dirs = [(root, 1)]; k = 0
    while k < len(dirs):
        n, _ = dirs[k]; k += 1
        dirs += [(c, k) for c in n.children if c.isdir]

    def dir_size(n):
        size = 0
        for rl in [48, 48] + [len(dirrec(c.name, 0, 0, c.isdir, dt)) for c in n.children]:
            if size % SEC + rl > SEC: size += SEC - size % SEC
            size += rl
        return secs(size) * SEC

    def ptname(n): return b'\0' if n is root else n.name
    pt_len = sum(8 + len(ptname(n)) + len(ptname(n)) % 2 for n, _ in dirs)
    pt_secs = secs(pt_len)
    lpt = 18; mpt = lpt + pt_secs; nxt = mpt + pt_secs
    for n, _ in dirs:
        n.size = dir_size(n); n.extent = nxt; nxt += n.size // SEC
    files = []

    def collect(n):
        for c in n.children:
            if c.isdir: collect(c)
            else: files.append(c)
    collect(root)
    for f in files:
        f.size = len(f.data) if f.data is not None else os.path.getsize(f.path)
        f.extent = nxt; nxt += secs(f.size)
    total = nxt

    parent = {id(root): root}
    for n, _ in dirs:
        for c in n.children:
            if c.isdir: parent[id(c)] = n

    def pt(le):
        out = bytearray()
        for n, pi in dirs:
            nm = ptname(n)
            out += bytes([len(nm), 0]) + (struct.pack('<IH', n.extent, pi) if le else struct.pack('>IH', n.extent, pi))
            out += nm + (b'\0' if len(nm) % 2 else b'')
        return bytes(out).ljust(pt_secs * SEC, b'\0')

    def dirdata(n):
        p = parent[id(n)]
        recs = [dirrec(b'\0', n.extent, n.size, True, dt), dirrec(b'\1', p.extent, p.size, True, dt)]
        recs += [dirrec(c.name, c.extent, c.size, c.isdir, dt) for c in n.children]
        out = bytearray()
        for r in recs:
            if len(out) % SEC + len(r) > SEC: out += bytes(SEC - len(out) % SEC)
            out += r
        return bytes(out).ljust(n.size, b'\0')

    pvd[80:88] = both32(total); pvd[132:140] = both32(pt_len)
    struct.pack_into('<I', pvd, 140, lpt); struct.pack_into('<I', pvd, 144, 0)
    struct.pack_into('>I', pvd, 148, mpt); struct.pack_into('>I', pvd, 152, 0)
    pvd[156:190] = dirrec(b'\0', root.extent, root.size, True, dt, xa=False)
    term = bytearray(SEC); term[0] = 255; term[1:7] = b'CD001\1'

    with open(out, 'wb') as o:
        o.write(head); o.write(pvd); o.write(term); o.write(pt(True)); o.write(pt(False))
        for n, _ in dirs:
            assert o.tell() == n.extent * SEC; o.write(dirdata(n))
        for f in files:
            assert o.tell() == f.extent * SEC
            if f.data is not None: o.write(f.data)
            else:
                with open(f.path, 'rb') as fi:
                    while True:
                        c = fi.read(1 << 22)
                        if not c: break
                        o.write(c)
            o.write(bytes(secs(f.size) * SEC - f.size))
        assert o.tell() == total * SEC
    print('wrote', out, total * SEC, 'disc id', DISC_ID, 'title', TITLE)


if __name__ == '__main__':
    main(*sys.argv[1:])
