r"""Make a PSP UMD-style ISO9660 image from a game folder (UMD_DATA.BIN + PSP_GAME/...), and verify one.

    python tools/mkiso.py make FOLDER OUT.iso [--volid NAME]
    python tools/mkiso.py verify OUT.iso FOLDER          (reads the image back: every byte of every file, and opens each the PSP's way)

Plain ISO9660 (2048-byte sectors, one primary volume descriptor, no Joliet), as UMD dumps are: file names keep
their case and carry no ';1' version, the system identifier is "PSP GAME". Files are stored in one extent each
(every PSP file is < 4 GiB). Every directory record ends with the 14-byte CD-XA field UMDs have. The PSP needs it: its disc
driver (isofs.prx) compares names as zero-terminated text, and that field starts with zeros. Without it a name with an
odd number of letters runs into the next record, so EBOOT.BIN is "not found" (80010002, #12). PPSSPP uses the stored length. Pure Python, no dependencies (bundled into Setup.exe).
"""
import os
import struct
import sys

SECTOR = 2048


def both16(v): return struct.pack('<H', v) + struct.pack('>H', v)
def both32(v): return struct.pack('<I', v) + struct.pack('>I', v)
def secs(n): return (n + SECTOR - 1) // SECTOR


# one date for everything (2026-01-01 00:00 UTC): the same folder gives the same image, whenever and wherever it is made
DIR_DATE = bytes([126, 1, 1, 0, 0, 0, 0])
VOL_DATE = b'2026010100000000\0'


def record(name, lba, size, isdir, xa=True):
    n = len(name)
    xa = b'\0\0\0\0' + (b'\x8d' if isdir else b'\x0d') + b'\x55XA' + bytes(6) if xa else b''
    ln = 33 + n + (1 - n % 2) + len(xa)          # padding byte after an even-length name
    r = bytes([ln, 0]) + both32(lba) + both32(size) + DIR_DATE + bytes([2 if isdir else 0, 0, 0]) + both16(1)
    r += bytes([n]) + name + (b'\0' if n % 2 == 0 else b'') + xa
    assert len(r) == ln
    return r


class Node:
    def __init__(self, name, path, isdir, parent=None):
        self.name, self.path, self.isdir, self.parent = name, path, isdir, parent
        self.kids = []; self.lba = 0; self.size = os.path.getsize(path) if not isdir else 0


SKIP = {'.lsw_full_build', '.pc_run_all_created'}     # build markers in the game folder: not part of the disc


def junk(name):
    """what the system's file manager leaves in a folder: not part of the disc"""
    return name.lower() in ('.ds_store', 'thumbs.db', 'desktop.ini') or name.startswith('._')


NAME_OK = set('ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.')     # isofs.prx refuses any other path


def psp_name(path):
    """Can the PSP open this path at all? (A file the game never opens may have another name.)"""
    return all(len(n) < 32 and set(n) <= NAME_OK for n in path.split('/'))


def scan(folder):
    root = Node(b'\0', folder, True)
    def walk(n):
        for e in sorted(os.listdir(n.path), key=lambda s: s.upper()):
            if n is root and e in SKIP or junk(e): continue
            p = os.path.join(n.path, e)
            k = Node(e.encode('ascii'), p, os.path.isdir(p), n)
            if len(k.name) > 200: raise SystemExit('name too long: ' + p)
            n.kids.append(k)
            if k.isdir: walk(k)
    walk(root)
    return root


def dir_bytes(n):
    """the directory's records: '.', '..', then the children; a record never crosses a sector boundary."""
    recs = [record(b'\0', n.lba, n.size, True), record(b'\1', (n.parent or n).lba, (n.parent or n).size, True)]
    recs += [record(k.name, k.lba, k.size, k.isdir) for k in n.kids]
    out = bytearray()
    for r in recs:
        if len(out) % SECTOR + len(r) > SECTOR: out += b'\0' * (SECTOR - len(out) % SECTOR)
        out += r
    return bytes(out)


def make(folder, out, volid='LSW2_RESTORED'):
    root = scan(folder)
    dirs = []                                  # breadth-first (path-table order)
    q = [root]
    while q:
        d = q.pop(0); dirs.append(d); q += [k for k in d.kids if k.isdir]
    # sizes of directories (two passes: the size does not depend on the lbas)
    for d in dirs: d.size = secs(len(dir_bytes(d))) * SECTOR
    # path tables
    num = {id(d): i + 1 for i, d in enumerate(dirs)}
    def ptab(big):
        b = bytearray()
        for d in dirs:
            nm = b'\1' if d is root else d.name; nm = b'\0' if d is root else nm
            pk = '>' if big else '<'
            b += bytes([len(nm), 0]) + struct.pack(pk + 'IH', 0, num[id(d.parent or d)]) + nm + (b'\0' if len(nm) % 2 else b'')
        return b
    ptsize = len(ptab(False))
    lba = 16 + 2                               # PVD, terminator
    pt_l = lba; lba += secs(ptsize)
    pt_m = lba; lba += secs(ptsize)
    for d in dirs: d.lba = lba; lba += d.size // SECTOR
    files = []
    def collect(d):
        for k in d.kids:
            if k.isdir: collect(k)
            else: files.append(k)
    collect(root)
    # PSP_GAME/SYSDIR first (boot files near the start, as on a UMD), then the rest in directory order
    files.sort(key=lambda k: 0 if os.sep + 'SYSDIR' + os.sep in k.path.upper() or k.path.upper().endswith('PARAM.SFO') else 1)
    for k in files:
        k.lba = lba; lba += max(1, secs(k.size)) if k.size else 0
        if not k.size: k.lba = 0
    total = lba
    def ptab_real(big):
        b = bytearray(); pk = '>' if big else '<'
        for d in dirs:
            nm = b'\0' if d is root else d.name
            b += bytes([len(nm), 0]) + struct.pack(pk + 'IH', d.lba, num[id(d.parent or d)]) + nm + (b'\0' if len(nm) % 2 else b'')
        return bytes(b)
    pad = lambda s, n: s.encode('ascii').ljust(n, b' ')[:n]
    pvd = bytearray(SECTOR)
    pvd[0:8] = b'\x01CD001\x01\x00'
    pvd[8:40] = pad('PSP GAME', 32); pvd[40:72] = pad(volid, 32)
    pvd[80:88] = both32(total); pvd[120:124] = both16(1); pvd[124:128] = both16(1); pvd[128:132] = both16(SECTOR)
    pvd[132:140] = both32(ptsize); pvd[140:144] = struct.pack('<I', pt_l); pvd[148:152] = struct.pack('>I', pt_m)
    pvd[156:190] = record(b'\0', root.lba, root.size, True, xa=False)
    pvd[190:318] = pad('', 128); pvd[318:446] = pad('', 128); pvd[446:574] = pad('', 128)
    pvd[574:702] = pad('', 128); pvd[702:739] = pad('', 37); pvd[739:776] = pad('', 37); pvd[776:813] = pad('', 37)
    d17 = VOL_DATE; z17 = b'0' * 16 + b'\0'
    pvd[813:830] = d17; pvd[830:847] = d17; pvd[847:864] = z17; pvd[864:881] = z17; pvd[881] = 1
    umd = next((k.path for k in root.kids if k.name == b'UMD_DATA.BIN'), None)
    if umd:                                    # the disc's id, as on a UMD: the driver tells discs apart by it
        with open(umd, 'rb') as i: b = i.read(32)
        pvd[883:883 + len(b)] = b
    pvd[1024:1032] = b'CD-XA001'
    term = bytearray(SECTOR); term[0:7] = b'\xffCD001\x01'
    tmp = out + '.part'
    with open(tmp, 'wb') as o:
        o.write(b'\0' * SECTOR * 16); o.write(pvd); o.write(term)
        for big in (False, True):
            b = ptab_real(big); o.write(b + b'\0' * (secs(len(b)) * SECTOR - len(b)))
        for d in dirs:
            b = dir_bytes(d); assert o.tell() == d.lba * SECTOR; o.write(b + b'\0' * (d.size - len(b)))
        for k in files:
            if not k.size: continue
            assert o.tell() == k.lba * SECTOR
            with open(k.path, 'rb') as i:
                while True:
                    c = i.read(1 << 22)
                    if not c: break
                    o.write(c)
            if k.size % SECTOR: o.write(b'\0' * (SECTOR - k.size % SECTOR))
        assert o.tell() == total * SECTOR
    os.replace(tmp, out)
    return total * SECTOR, len(files)


# ---- independent reader (verify) ----
def read_tree(iso):
    f = open(iso, 'rb')
    def rd(lba, n): f.seek(lba * SECTOR); return f.read(n)
    pvd = rd(16, SECTOR)
    if pvd[0:6] != b'\x01CD001': raise SystemExit('no primary volume descriptor')
    rlba, rsize = struct.unpack_from('<I', pvd, 156 + 2)[0], struct.unpack_from('<I', pvd, 156 + 10)[0]
    out = {}
    def walk(lba, size, pre):
        d = rd(lba, size); p = 0
        while p < size:
            ln = d[p]
            if ln == 0: p = (p // SECTOR + 1) * SECTOR; continue
            elba, esz = struct.unpack_from('<I', d, p + 2)[0], struct.unpack_from('<I', d, p + 10)[0]
            fl = d[p + 25]; nl = d[p + 32]; nm = d[p + 33:p + 33 + nl]
            if nm not in (b'\0', b'\1'):
                path = pre + nm.decode('ascii')
                if fl & 2: walk(elba, esz, path + '/')
                else: out[path] = (elba, esz)
            p += ln
    walk(rlba, rsize, '')
    return f, out


def psp_open(f, path):
    """The sector isofs.prx would open for path, or None (after uofw src/kd/isofs: path table, then a text compare with each
    record of the directory, read 4096 bytes at a time)."""
    def rd(lba, n): f.seek(lba * SECTOR); return f.read(n)
    if not psp_name(path): return None
    pvd = rd(16, SECTOR); tsize, = struct.unpack_from('<I', pvd, 132); tab = rd(struct.unpack_from('<I', pvd, 140)[0], secs(tsize) * SECTOR)
    dirs, p = [], 0                            # (name, sector, parent)
    while p < tsize:
        n = tab[p]; lba, par = struct.unpack_from('<IH', tab, p + 2); dirs.append((tab[p + 8:p + 8 + n], lba, par)); p += 8 + n + n % 2
    *way, name = path.encode('ascii').split(b'/'); cur = 1
    for d in way:
        cur = next((k + 1 for k, (nm, _, par) in enumerate(dirs) if k and nm == d and par == cur), None)
        if cur is None: return None
    lba = dirs[cur - 1][1]; size, = struct.unpack_from('<I', rd(lba, SECTOR), 10)
    for at in range(0, size, 2 * SECTOR):
        b = rd(lba + at // SECTOR, min(2 * SECTOR, size - at)) + b'\0'; p = 0
        while p < len(b) - 1:
            if not b[p]: p += 1; continue
            if b[p + 33] > 1 and b[p + 33:b.index(b'\0', p + 33)] == name: return struct.unpack_from('<I', b, p + 2)[0]
            p += b[p]
    return None


def verify(iso, folder):
    f, tree = read_tree(iso)
    want = {}
    for dp, _, fs in os.walk(folder):
        for n in fs:
            p = os.path.join(dp, n)
            if dp == folder and n in SKIP or junk(n): continue
            want[os.path.relpath(p, folder).replace(os.sep, '/')] = p
    bad = sorted(set(want) ^ set(tree))
    odd = sorted(r for r in want if not psp_name(r))             # not the game's: nothing in it has such a name
    if odd: print('note: a PSP cannot open files with these names: %s' % ', '.join(odd[:10]))
    for rel, p in sorted(want.items()):
        if rel not in tree: continue
        lba, size = tree[rel]
        if psp_name(rel) and psp_open(f, rel) != lba: bad.append(rel + ' (a PSP would not find it)'); continue
        if size != os.path.getsize(p): bad.append(rel + ' (size)'); continue
        f.seek(lba * SECTOR); left = size
        with open(p, 'rb') as i:                                 # byte for byte: no hash needed with both at hand
            while left:
                c = f.read(min(left, 1 << 22))
                if not c or c != i.read(len(c)): break
                left -= len(c)
        if left: bad.append(rel + ' (data)')
    return len(tree), bad


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == 'make':
        vol = a[a.index('--volid') + 1] if '--volid' in a else 'LSW2_RESTORED'
        size, n = make(a[1], a[2], vol); print('wrote %s: %d files, %.1f MB' % (a[2], n, size / 1048576))
    elif len(a) == 3 and a[0] == 'verify':
        n, bad = verify(a[1], a[2]); print('%d files in the image; %s' % (n, 'all match' if not bad else 'MISMATCH: ' + ', '.join(bad[:20])))
        sys.exit(1 if bad else 0)
    else:
        print(__doc__); sys.exit(2)
