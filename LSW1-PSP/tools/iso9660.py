"""Minimal read-only ISO9660 reader (PS2 DVDs, PSP UMD images). No dependencies.

Names keep their case; a trailing ';1' version suffix is dropped. Lookups are case-insensitive.
    iso = ISO(path); iso.walk() -> [(path, extent, size, is_dir)]; iso.extract(path, dest); iso.read(path)"""
import os
import struct

SEC = 2048


class ISO:
    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        self.f.seek(16 * SEC)
        pvd = self.f.read(SEC)
        if pvd[0] != 1 or pvd[1:6] != b'CD001':
            raise ValueError('%s: not an ISO9660 image' % path)
        self.volume_id = pvd[40:72].decode('ascii', 'replace').strip()
        root = pvd[156:190]
        self.root = (struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0])
        self._index = None

    def close(self):
        self.f.close()

    def __enter__(self): return self

    def __exit__(self, *a): self.close()

    def _dir(self, extent, size):
        self.f.seek(extent * SEC)
        data = self.f.read(size)
        out, i = [], 0
        while i < len(data):
            n = data[i]
            if n == 0:                                   # records never cross a sector: skip to the next one
                i = (i // SEC + 1) * SEC
                continue
            ext, sz = struct.unpack_from('<I', data, i + 2)[0], struct.unpack_from('<I', data, i + 10)[0]
            flags, ln = data[i + 25], data[i + 32]
            name = data[i + 33:i + 33 + ln]
            if name not in (b'\0', b'\1'):
                nm = name.decode('latin-1')
                if nm.endswith(';1'): nm = nm[:-2]
                if nm.endswith('.') and not flags & 2: nm = nm[:-1]
                out.append((nm, ext, sz, bool(flags & 2)))
            i += n
        return out

    def walk(self):
        """Every entry as (path with '/' separators, extent, size, is_dir), parents first."""
        if self._index is None:
            res, todo = [], [('', self.root)]
            while todo:
                base, (ext, sz) = todo.pop(0)
                for nm, e, s, d in self._dir(ext, sz):
                    p = base + '/' + nm if base else nm
                    res.append((p, e, s, d))
                    if d: todo.append((p, (e, s)))
            self._index = res
        return self._index

    def entry(self, path):
        want = path.strip('/').lower()
        for p, e, s, d in self.walk():
            if p.lower() == want: return p, e, s, d
        raise FileNotFoundError('%s: no %s' % (self.path, path))

    def read(self, path):
        _, e, s, _ = self.entry(path)
        self.f.seek(e * SEC)
        return self.f.read(s)

    def extract(self, path, dest, progress=None):
        """Stream one file to dest (directories created)."""
        _, e, s, _ = self.entry(path)
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        self.f.seek(e * SEC)
        left = s
        with open(dest, 'wb') as o:
            while left:
                b = self.f.read(min(left, 1 << 22))
                if not b: raise IOError('%s: truncated at %s' % (self.path, path))
                o.write(b); left -= len(b)
                if progress: progress(s - left, s)

    def extract_tree(self, dest, skip=()):
        """Whole disc into dest, keeping the exact name case. skip: lower-case paths left out."""
        for p, e, s, d in self.walk():
            q = os.path.join(dest, *p.split('/'))
            if d: os.makedirs(q, exist_ok=True)
            elif p.lower() not in skip: self.extract(p, q)
