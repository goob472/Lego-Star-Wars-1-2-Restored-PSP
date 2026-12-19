r"""Disc images for the Setup (#19): read a game disc straight from its image, no extraction by the player.

Formats, all read with Python's own zlib / lzma (and compression.zstd where the Python has it); no extra tools:
  .iso / .img   ISO 9660 image with 2048-byte sectors (PSP UMD; PS2 DVD or CD: the ISO 9660 side of the UDF bridge)
  .bin          a lone raw CD track: the sector layout (2352 / 2336 / 2048) is found from the ISO 9660 header
  .cue (+ .bin) the first data track named by the cue sheet (MODE1/2048, MODE1/2352, MODE2/2336, MODE2/2352, CDI/2352)
  .cso          CISO v1 (compressed PSP image): raw deflate blocks
  .chd          MAME CHD v5 (chdman 0.146 and later): DVD (createdvd), CD (createcd) and raw images; codecs zlib,
                lzma, huff, flac, zstd and the CD ones cdzl, cdlz, cdfl, cdzs. The map and every hunk are checked with
                their CRC-16; the sync header and ECC chdman removed from CD sectors are regenerated for that check.

    python tools/discimg.py ls IMAGE
    python tools/discimg.py extract IMAGE DEST [PATH ...]     (case-insensitive paths; all files when none are given)

The images stay where the player keeps them: the Setup reads only the files the build needs into its own work folder.
"""
import binascii
import lzma
import os
import struct
import sys
import zlib

SECTOR = 2048
EXTS = ('.iso', '.img', '.bin', '.cue', '.cso', '.chd')


class ImageError(Exception):
    pass


# ---------------------------------------------------------------------------------------------------- sector sources
class RawSectors:
    """Sectors of a plain file: `size` bytes per sector, the 2048 user bytes at `skip`, the first one at `start`."""

    def __init__(self, path, size=SECTOR, skip=0, start=0):
        self.f = open(path, 'rb'); self.size, self.skip, self.start = size, skip, start
        self.count = max(0, (os.path.getsize(path) - start) // size)

    def read(self, lba, n):
        self.f.seek(self.start + lba * self.size)
        d = self.f.read(n * self.size)
        if self.size == SECTOR: return d
        return b''.join(d[i + self.skip:i + self.skip + SECTOR] for i in range(0, len(d) - self.size + 1, self.size))

    def close(self): self.f.close()


# the layouts of a raw CD track: (bytes per sector, offset of the user data)
CD_MODES = {'MODE1/2048': (2048, 0), 'MODE1/2352': (2352, 16), 'MODE2/2336': (2336, 8), 'MODE2/2352': (2352, 24),
            'CDI/2352': (2352, 24), 'MODE2/2048': (2048, 0)}


def sniff_layout(path):
    """(size, skip) of a raw image whose ISO 9660 volume descriptor is at sector 16, or None."""
    with open(path, 'rb') as f:
        for size, skip in ((2048, 0), (2352, 16), (2352, 24), (2336, 8)):
            f.seek(16 * size + skip)
            if f.read(6)[1:6] == b'CD001': return size, skip
    return None


def parse_cue(path):
    """(bin path, sector size, user data offset, byte offset of the track) of the cue sheet's first data track."""
    base = os.path.dirname(os.path.abspath(path)); cur = None
    raw = open(path, 'rb').read()
    try: text = raw.decode('utf-8-sig')
    except UnicodeDecodeError: text = raw.decode('latin-1')     # cue sheets written on Windows (cp1252 names)
    track = None
    for ln in text.splitlines():
        w = ln.strip().split()
        if not w: continue
        k = w[0].upper()
        if k == 'FILE':
            name = ln.strip()[4:].strip()
            name = name[1:name.index('"', 1)] if name.startswith('"') else name.rsplit(None, 1)[0]
            cur = name
        elif k == 'TRACK' and len(w) >= 3:
            track = w[2].upper()
        elif k == 'INDEX' and len(w) >= 3 and w[1] == '01' and track and track != 'AUDIO':
            if track not in CD_MODES: raise ImageError('%s: track type %s is not supported' % (os.path.basename(path), track))
            if cur is None: raise ImageError('%s: no FILE line before the data track' % os.path.basename(path))
            m, s, fr = (int(x) for x in w[2].split(':'))
            size, skip = CD_MODES[track]
            p = os.path.join(base, cur)
            if not os.path.isfile(p):          # cue sheets often differ in case from the file on disk
                hit = [n for n in os.listdir(base) if n.lower() == os.path.basename(cur).lower()]
                if not hit: raise ImageError('%s: the track file %s is missing' % (os.path.basename(path), cur))
                p = os.path.join(base, hit[0])
            return p, size, skip, ((m * 60) + s) * 75 * size + fr * size
    raise ImageError('%s: no data track' % os.path.basename(path))


class CsoSectors:
    """CISO v1: a header, an index of (blocks + 1) words (bit 31: stored, not deflated), raw deflate blocks."""

    def __init__(self, path):
        self.f = open(path, 'rb')
        h = self.f.read(24)
        if h[:4] == b'ZISO': raise ImageError('ZSO (LZ4) images are not supported: use .cso or .iso')
        if len(h) < 24: raise ImageError('the CSO file is cut short')
        hsize, total, self.bsize, ver, self.align = struct.unpack('<IQIBB', h[4:22])
        if ver > 1: raise ImageError('CSO version %d is not supported (CSO v1 is; maxcso --format=cso1)' % ver)
        if self.bsize < SECTOR or self.bsize % SECTOR: raise ImageError('CSO block size %d is not supported' % self.bsize)
        n = (total + self.bsize - 1) // self.bsize
        self.f.seek(24); ix = self.f.read(4 * (n + 1))
        if len(ix) < 4 * (n + 1): raise ImageError('the CSO file is cut short')
        self.index = struct.unpack('<%dI' % (n + 1), ix)
        self.total = total; self.count = total // SECTOR; self.per = self.bsize // SECTOR; self.cache = (-1, b'')

    def block(self, b):
        if self.cache[0] == b: return self.cache[1]
        a, z = self.index[b], self.index[b + 1]
        off, end = (a & 0x7fffffff) << self.align, (z & 0x7fffffff) << self.align
        self.f.seek(off)
        if a & 0x80000000: d = self.f.read(min(self.bsize, self.total - b * self.bsize))
        else:
            try: d = zlib.decompressobj(-15).decompress(self.f.read(end - off), self.bsize)
            except zlib.error as e: raise ImageError('CSO block %d is damaged (%s)' % (b, e))
        if len(d) != min(self.bsize, self.total - b * self.bsize):      # the last block may be short
            raise ImageError('CSO block %d is damaged (%d bytes)' % (b, len(d)))
        self.cache = (b, d); return d

    def read(self, lba, n):
        out = []
        if lba < 0 or lba + n > self.count: raise ImageError('a read past the end of the CSO image (damaged image?)')
        for s in range(lba, lba + n):
            b, o = divmod(s, self.per); out.append(self.block(b)[o * SECTOR:(o + 1) * SECTOR])
        return b''.join(out)

    def close(self): self.f.close()


# ---------------------------------------------------------------------------------------------------- CHD v5
class BitIn:
    """MSB-first bit reader (MAME's bitstream_in); reads past the end return zero bits."""

    def __init__(self, data):
        self.d = data; self.pos = 0; self.acc = 0; self.bits = 0

    def peek(self, n):
        while self.bits < n:
            if self.pos >= len(self.d) + 8: raise ImageError('the data ends early (damaged image?)')
            b = self.d[self.pos] if self.pos < len(self.d) else 0
            self.pos += 1; self.acc = (self.acc << 8) | b; self.bits += 8
        return (self.acc >> (self.bits - n)) & ((1 << n) - 1)

    def remove(self, n):
        self.bits -= n; self.acc &= (1 << self.bits) - 1

    def read(self, n):
        if n == 0: return 0
        v = self.peek(n); self.remove(n); return v

    def byte_pos(self):
        """bytes consumed, rounded up to a whole byte (FLAC frame ends, the CD codecs' subcode start)"""
        return self.pos - self.bits // 8


class Huffman:
    """MAME's huffman_decoder: canonical codes from code lengths (longest codes get the lowest numbers)."""

    def __init__(self, lengths):
        hist = [0] * 33
        for n in lengths: hist[n] += 1
        start = 0
        for ln in range(32, 0, -1):
            nxt = (start + hist[ln]) >> 1
            if ln != 1 and nxt * 2 != start + hist[ln]: raise ImageError('CHD: bad Huffman tree')
            hist[ln] = start; start = nxt
        self.maxbits = max(lengths) if lengths else 0
        if self.maxbits > 16: raise ImageError('CHD: bad Huffman tree')
        self.table = None; self.ranges = []
        for sym, n in enumerate(lengths):
            if n <= 0: continue
            code = hist[n]; hist[n] += 1
            sh = self.maxbits - n
            if (code + 1) << sh > 1 << self.maxbits: raise ImageError('CHD: bad Huffman tree')
            self.ranges.append(((code << sh, (code + 1) << sh), (sym, n)))

    def arrays(self, np):
        """(symbols, lengths) by code window, as numpy arrays; a window no code starts has length 0"""
        sym = np.zeros(1 << self.maxbits, np.uint8); ln = np.zeros(1 << self.maxbits, np.int32)
        for s_, n in self.ranges: sym[s_[0]:s_[1]] = n[0]; ln[s_[0]:s_[1]] = n[1]
        return sym, ln

    def decode(self, bi):
        if not self.maxbits: return 0
        if self.table is None:
            self.table = [None] * (1 << self.maxbits)
            for (a, z), e in self.ranges: self.table[a:z] = [e] * (z - a)
        e = self.table[bi.peek(self.maxbits)]
        if e is None: raise ImageError('CHD: bad Huffman code')
        bi.remove(e[1]); return e[0]

    @staticmethod
    def rle(bi, numcodes, maxbits):
        """import_tree_rle"""
        nb = 5 if maxbits >= 16 else 4 if maxbits >= 8 else 3
        out = []
        while len(out) < numcodes:
            v = bi.read(nb)
            if v != 1: out.append(v)
            else:
                v = bi.read(nb)
                if v == 1: out.append(v)
                else: out += [v] * (bi.read(nb) + 3)
        return Huffman(out[:numcodes])

    @staticmethod
    def huff(bi, numcodes):
        """import_tree_huffman: the code lengths, themselves coded with a small Huffman tree"""
        small = [bi.read(3)]; start = bi.read(3) + 1; count = 0
        for i in range(1, 24):
            if i < start or count == 7: small.append(0)
            else:
                count = bi.read(3); small.append(0 if count == 7 else count)
        sh = Huffman(small)
        temp = numcodes - 9; rlebits = 0
        while temp: temp >>= 1; rlebits += 1
        out = []; last = 0
        while len(out) < numcodes:
            v = sh.decode(bi)
            if v: last = v - 1; out.append(last)
            else:
                c = bi.read(3) + 2
                if c == 9: c += bi.read(rlebits)
                out += [last] * min(c, numcodes - len(out))
        return Huffman(out)


def flac_samples(data, nsamples, channels=2, bps=16):
    """FLAC frames (no stream header, as CHD stores them) -> (interleaved samples, bytes used)."""
    bi = BitIn(data); out = []
    while len(out) < nsamples * channels:
        if bi.read(14) != 0x3ffe: raise ImageError('CHD: bad FLAC frame')
        bi.read(2); bsc = bi.read(4); src = bi.read(4); ch = bi.read(4); ssc = bi.read(3); bi.read(1)
        v = bi.read(8)                                                  # frame / sample number (UTF-8 coded)
        n = 0
        while v & 0x80: v = (v << 1) & 0xff; n += 1
        for _ in range(max(0, n - 1)): bi.read(8)
        if bsc == 1: bs = 192
        elif 2 <= bsc <= 5: bs = 576 << (bsc - 2)
        elif bsc == 6: bs = bi.read(8) + 1
        elif bsc == 7: bs = bi.read(16) + 1
        elif bsc >= 8: bs = 256 << (bsc - 8)
        else: raise ImageError('CHD: bad FLAC block size')
        if src == 12: bi.read(8)
        elif src in (13, 14): bi.read(16)
        sbits = {0: bps, 1: 8, 2: 12, 4: 16, 5: 20, 6: 24}.get(ssc, bps)
        bi.read(8)                                                      # header CRC-8
        nch = ch + 1 if ch < 8 else 2
        subs = []
        for c in range(nch):
            extra = 1 if (ch == 8 and c == 1) or (ch == 9 and c == 0) or (ch == 10 and c == 1) else 0
            subs.append(flac_subframe(bi, bs, sbits + extra))
        if ch == 8: subs[1] = [l - s for l, s in zip(subs[0], subs[1])]                     # left / side
        elif ch == 9: subs[0] = [s + r for s, r in zip(subs[0], subs[1])]                   # side / right
        elif ch == 10:                                                                        # mid / side
            m = []; s2 = []
            for mid, side in zip(subs[0], subs[1]):
                mid = (mid << 1) | (side & 1); m.append((mid + side) >> 1); s2.append((mid - side) >> 1)
            subs = [m, s2]
        bi.read(bi.bits % 8); bi.read(16)                              # byte alignment, frame CRC-16
        for i in range(bs):
            for c in range(nch): out.append(subs[c][i])
    return out[:nsamples * channels], bi.byte_pos()


def _signed(v, n): return v - (1 << n) if v & (1 << (n - 1)) else v


def flac_subframe(bi, bs, bps):
    bi.read(1); t = bi.read(6); wasted = 0
    if bi.read(1):
        wasted = 1
        while not bi.read(1): wasted += 1
        bps -= wasted
    if t == 0: s = [_signed(bi.read(bps), bps)] * bs
    elif t == 1: s = [_signed(bi.read(bps), bps) for _ in range(bs)]
    elif 8 <= t <= 12:
        order = t & 7
        s = [_signed(bi.read(bps), bps) for _ in range(order)]
        s += flac_residual(bi, bs, order)
        coef = ([], [1], [2, -1], [3, -3, 1], [4, -6, 4, -1])[order]
        for i in range(order, bs): s[i] += sum(c * s[i - 1 - j] for j, c in enumerate(coef))
    elif t >= 32:
        order = (t & 31) + 1
        s = [_signed(bi.read(bps), bps) for _ in range(order)]
        prec = bi.read(4) + 1; shift = _signed(bi.read(5), 5)
        coef = [_signed(bi.read(prec), prec) for _ in range(order)]
        s += flac_residual(bi, bs, order)
        for i in range(order, bs): s[i] += sum(c * s[i - 1 - j] for j, c in enumerate(coef)) >> shift
    else: raise ImageError('CHD: bad FLAC subframe')
    return [x << wasted for x in s] if wasted else s


def flac_residual(bi, bs, order):
    method = bi.read(2); pbits, esc = (4, 15) if method == 0 else (5, 31)
    po = bi.read(4); out = []
    for p in range(1 << po):
        n = (bs >> po) - (order if p == 0 else 0)
        k = bi.read(pbits)
        if k == esc:
            nb = bi.read(5); out += [_signed(bi.read(nb), nb) if nb else 0 for _ in range(n)]
        else:
            for _ in range(n):
                q = 0
                while not bi.read(1): q += 1
                u = (q << k) | bi.read(k)
                out.append((u >> 1) ^ -(u & 1))
    return out


def flac_block(bytes_, limit):
    """chd_flac_compressor::blocksize"""
    b = bytes_ // 4
    while b > limit: b //= 2
    return b


def _pack16(samples, big):
    return struct.pack(('>%dh' if big else '<%dh') % len(samples), *samples)


CD_FRAME, CD_DATA, CD_SUB = 2448, 2352, 96
CD_TYPES = {'MODE1': 0, 'MODE1/2048': 0, 'MODE1_RAW': 16, 'MODE1/2352': 16, 'MODE2': 8, 'MODE2/2336': 8,
            'MODE2_FORM1': 0, 'MODE2/2048': 0, 'MODE2_FORM_MIX': 8, 'MODE2_RAW': 24, 'MODE2/2352': 24, 'CDI/2352': 24}


class ChdSectors:
    """MAME CHD v5 (lib/util/chd.cpp, chdcodec.cpp, cdrom.cpp): a DVD or raw image is 2048-byte units, a CD image is
    2448-byte frames (2352 sector bytes + 96 subcode) and the data track's user data sits inside each frame."""

    def __init__(self, path):
        self.f = open(path, 'rb'); h = self.f.read(124)
        if h[:8] != b'MComprHD': raise ImageError('not a CHD file')
        if len(h) < 124: raise ImageError('the CHD file is cut short')
        ver = struct.unpack('>I', h[12:16])[0]
        if ver != 5: raise ImageError('CHD version %d: only version 5 is read (convert it with "chdman copy -i OLD.chd -o NEW.chd")' % ver)
        self.codecs = [h[16 + 4 * i:20 + 4 * i] for i in range(4)]
        self.logical, mapoff, metaoff = struct.unpack('>QQQ', h[32:56])
        self.hunk, self.unit = struct.unpack('>II', h[56:64])
        if any(h[104:124]): raise ImageError('this CHD is a difference file and needs its parent CHD; use a complete one')
        for c in self.codecs:
            if c != b'\0\0\0\0' and c not in CODECS: raise ImageError('CHD codec %r is not supported' % c.decode('latin-1'))
            if c in (b'zstd', b'cdzs') and _zstd() is None: raise ImageError('this CHD uses zstd, which this Python cannot read')
        self.nhunks = (self.logical + self.hunk - 1) // self.hunk
        self.map = self.read_map(mapoff)
        self.meta = self.read_meta(metaoff)
        self.cache = {}
        self.cd = None
        tracks = [dict(x.split(':', 1) for x in v.decode('latin-1').strip('\0').split() if ':' in x)
                  for t, v in self.meta if t in (b'CHT2', b'CHTR')]
        if any(t == b'CHCD' for t, _ in self.meta): raise ImageError('CHD: old binary CD metadata is not supported')
        tracks.sort(key=lambda f: int(f.get('TRACK', 0)))
        if tracks:
            frame = 0
            for f in tracks:
                typ, frames = f.get('TYPE', ''), int(f.get('FRAMES', 0))
                pre = int(f.get('PREGAP', 0)) if f.get('PGTYPE', '').startswith('V') else 0
                if typ != 'AUDIO':
                    if typ not in CD_TYPES: raise ImageError('CHD: CD track type %s is not supported' % typ)
                    self.cd = (frame + pre, CD_TYPES[typ]); self.count = frames - pre; break
                frame += (frames + 3) // 4 * 4                         # every track is padded to 4 frames
            if self.cd is None: raise ImageError('CHD: the CD has no data track')
        else:
            self.count = self.logical // SECTOR

    def read_map(self, mapoff):
        n = self.nhunks
        if self.codecs[0] == b'\0\0\0\0':                               # uncompressed CHD: one hunk number per entry
            self.f.seek(mapoff); raw = struct.unpack('>%dI' % n, self.f.read(4 * n))
            return [(4, o * self.hunk, self.hunk, None) if o else (14, 0, 0, None) for o in raw]   # 0: never written
        self.f.seek(mapoff); hd = self.f.read(16)
        if len(hd) < 16: raise ImageError('the CHD file is cut short')
        mapbytes = struct.unpack('>I', hd[:4])[0]; first = int.from_bytes(hd[4:10], 'big')
        lbits, sbits, pbits = hd[12], hd[13], hd[14]
        mp = self.f.read(mapbytes)
        if len(mp) < mapbytes: raise ImageError('the CHD file is cut short')
        bi = BitIn(mp)
        tree = Huffman.rle(bi, 16, 8)
        types = []; last = 0; rep = 0
        for _ in range(n):
            if rep: types.append(last); rep -= 1; continue
            v = tree.decode(bi)
            if v == 7: types.append(last); rep = 2 + tree.decode(bi)
            elif v == 8: types.append(last); rep = 2 + 16 + (tree.decode(bi) << 4); rep += tree.decode(bi)
            else: types.append(v); last = v
        out = []; cur = first; last_self = 0
        for t in types:
            if t <= 3: ln = bi.read(lbits); out.append((t, cur, ln, bi.read(16))); cur += ln
            elif t == 4: out.append((4, cur, self.hunk, bi.read(16))); cur += self.hunk
            elif t == 5: last_self = bi.read(sbits); out.append((5, last_self, 0, None))
            elif t == 9: out.append((5, last_self, 0, None))
            elif t == 10: last_self += 1; out.append((5, last_self, 0, None))
            elif t in (6, 11, 12, 13): raise ImageError('this CHD needs its parent CHD; use a complete one')
            else: raise ImageError('CHD map is damaged')
        # the map's own CRC-16, over 12 bytes per hunk as MAME keeps them: type, length (3), offset (6), CRC
        raw = bytearray()
        for i, (t, off, ln, crc) in enumerate(out):
            if t == 5:
                if off >= i: raise ImageError('CHD map is damaged')
                raw += bytes((5,)) + bytes(3) + off.to_bytes(6, 'big') + bytes(2)
            else: raw += bytes((t,)) + ln.to_bytes(3, 'big') + off.to_bytes(6, 'big') + crc.to_bytes(2, 'big')
        if binascii.crc_hqx(bytes(raw), 0xffff) != struct.unpack('>H', hd[10:12])[0]: raise ImageError('CHD map is damaged (its check failed)')
        return out

    def read_meta(self, off):
        out = []; seen = set()
        while off:
            if off in seen or len(seen) > 1000: raise ImageError('CHD metadata is damaged')
            seen.add(off)
            self.f.seek(off); h = self.f.read(16)
            if len(h) < 16: break
            tag = h[:4]; ln = int.from_bytes(h[5:8], 'big'); nxt = struct.unpack('>Q', h[8:16])[0]
            out.append((tag, self.f.read(ln))); off = nxt
        return out

    def hunk_data(self, n):
        d = self.cache.get(n)
        if d is not None: return d
        t, off, ln, crc = self.map[n]
        if t == 5: d = self.hunk_data(off)
        elif t == 14: d = bytes(self.hunk)
        else:
            self.f.seek(off); raw = self.f.read(ln)
            if t == 4: d = raw
            else:
                try: d = CODECS[self.codecs[t]](self, raw, self.hunk)
                except ImageError: raise
                except Exception as e: raise ImageError('CHD hunk %d is damaged (%s)' % (n, e))
            if len(d) != self.hunk or (crc is not None and binascii.crc_hqx(d, 0xffff) != crc):
                raise ImageError('CHD hunk %d is damaged (its check failed)' % n)
        if len(self.cache) > 64: self.cache.clear()
        self.cache[n] = d; return d

    def bytes_at(self, pos, n):
        if pos < 0 or pos + n > self.nhunks * self.hunk: raise ImageError('a read past the end of the CHD image (damaged image?)')
        out = []
        while n > 0:
            h, o = divmod(pos, self.hunk); d = self.hunk_data(h)[o:o + n]
            out.append(d); pos += len(d); n -= len(d)
        return b''.join(out)

    def read(self, lba, n):
        if self.cd is None: return self.bytes_at(lba * SECTOR, n * SECTOR)
        first, skip = self.cd
        return b''.join(self.bytes_at((first + s) * CD_FRAME + skip, SECTOR) for s in range(lba, lba + n))

    def close(self): self.f.close()


def _zstd():
    try:
        from compression import zstd
        return zstd
    except ImportError:
        return None


def _inflate(data, n): return zlib.decompressobj(-15).decompress(data, n)


def _unlzma(data, n):
    """CHD's LZMA: raw LZMA1 (lc 3, lp 0, pb 2), no end marker; a dictionary as large as the output is enough."""
    d = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'dict_size': max(1 << 12, n),
                                                              'lc': 3, 'lp': 0, 'pb': 2}])
    return d.decompress(data, n)


def _unzstd(data, n): return _zstd().decompress(data)[:n]


def _huff(chd, data, n):
    bi = BitIn(data); t = Huffman.huff(bi, 256)
    start = bi.pos * 8 - bi.bits                                       # bit position of the first code
    try:
        import numpy as np
    except ImportError:
        return bytes(t.decode(bi) for _ in range(n))
    # every bit position decoded at once: the code window there, its symbol and length; the n codes actually read
    # are found by pointer doubling (next^(2^k)) instead of a loop in Python
    L = t.maxbits; nb = len(data) * 8
    if L == 0: return bytes(n)
    b = np.frombuffer(bytes(data) + bytes(4), np.uint8).astype(np.int32)
    v24 = (b[:-2] << 16) | (b[1:-1] << 8) | b[2:]                     # 24 bits from each byte (L + 7 <= 23)
    p = np.arange(nb + 1, dtype=np.int32)
    w = (v24[p >> 3] >> (24 - L - (p & 7))) & ((1 << L) - 1)
    sym, ln = t.arrays(np)                                             # a code the tree lacks has length 0
    nxt = np.minimum(p + ln[w], nb).astype(np.int32); nxt[nb] = nb   # past the end: stays at the sentinel
    pos = np.empty(n, np.int32); pos[0] = start; k = 1; jump = nxt
    while k < n:
        m = min(k, n - k); pos[k:k + m] = jump[pos[:m]]; k += m
        if k < n: jump = jump[jump]
    if pos[-1] >= nb or not ln[w[pos]].all(): raise ImageError('CHD: Huffman hunk is damaged')
    return sym[w[pos]].tobytes()


def _flac(chd, data, n):
    if data[:1] not in (b'L', b'B'): raise ImageError('CHD: bad FLAC hunk')
    s, _ = flac_samples(data[1:], n // 4)
    return _pack16(s, data[:1] == b'B')


_ECC = None


def _ecc_tables(np):
    """CD-ROM ECC (ECMA-130 annex A; MAME cdrom.cpp ecc_generate): GF(2^8) tables and the Q parity's byte order."""
    global _ECC
    if _ECC is None:
        F = np.zeros(256, np.uint8); B = np.zeros(256, np.uint8)
        for i in range(256):
            j = ((i << 1) ^ (0x11d if i & 0x80 else 0)) & 0xff; F[i] = j; B[i ^ j] = i
        qi = np.array([[((m >> 1) * 86 + (m & 1) + k * 88) % 2236 for m in range(52)] for k in range(43)])
        _ECC = (F, B, qi)
    return _ECC


def ecc_fill(np, frames):
    """Restore the sync header and the P and Q parity of whole raw sectors (a numpy (n, 2352) uint8 array, in place),
    as chdman removed them. P covers bytes 12..2075 (86 columns of 24), Q bytes 12..2247 (52 diagonals of 43); a mode 2
    sector's header is taken as zero, as for an XA Form 1 sector."""
    F, B, qi = _ecc_tables(np)
    frames[:, :12] = np.frombuffer(b'\x00' + b'\xff' * 10 + b'\x00', np.uint8)
    hdr = frames[:, 12:16].copy(); m2 = frames[:, 15] == 2
    frames[m2, 12:16] = 0
    for majc, base in ((86, 2076), (52, 2248)):                         # Q covers the P parity: P first
        rows = frames[:, 12:2076].reshape(-1, 24, 86) if majc == 86 else frames[:, 12:2248][:, qi]
        a = np.zeros((len(frames), majc), np.uint8)
        for k in range(rows.shape[1]): a = F[a ^ rows[:, k, :]]
        b = np.bitwise_xor.reduce(rows, axis=1)
        a = B[F[a] ^ b]
        frames[:, base:base + majc] = a; frames[:, base + majc:base + 2 * majc] = a ^ b
    frames[:, 12:16] = hdr


def _cd(base):
    """cdzl / cdlz / cdzs: the ECC flags of the hunk's frames, the length of the sector data, the sector data of every
    frame in one block (zlib / lzma / zstd), then the subcode of every frame in another (zlib / zlib / zstd). cdfl: FLAC
    sector data (16-bit big-endian samples) straight away, then the zlib subcode. A flagged frame had its sync header
    and ECC removed (chdman does that for every sector whose ECC was right): they are regenerated, so that the whole
    hunk can be held against its CRC-16, as MAME does."""
    sub = _unzstd if base == 'zstd' else _inflate

    def dec(chd, data, n):
        frames = n // CD_FRAME
        if base == 'flac':
            s, used = flac_samples(data, frames * CD_DATA // 4); sec = _pack16(s, True); flags = b''; rest = data[used:]
        else:
            cl = 2 if n < 65536 else 3; ecc = (frames + 7) // 8
            clen = int.from_bytes(data[ecc:ecc + cl], 'big'); body = data[ecc + cl:]; flags = data[:ecc]
            sec = {'zlib': _inflate, 'lzma': _unlzma, 'zstd': _unzstd}[base](body[:clen], frames * CD_DATA); rest = body[clen:]
        if len(sec) != frames * CD_DATA: raise ImageError('CHD: short CD hunk')
        sc = sub(rest, frames * CD_SUB)
        if len(sc) != frames * CD_SUB: raise ImageError('CHD: short CD subcode')
        fl = [i for i in range(frames) if flags and flags[i // 8] >> (i % 8) & 1]
        if fl:
            try:
                import numpy as np
            except ImportError:
                raise ImageError('reading a CD CHD needs numpy (the Setup has it)')
            a = np.frombuffer(sec, np.uint8).reshape(frames, CD_DATA).copy()
            sel = a[fl]; ecc_fill(np, sel); a[fl] = sel; sec = a.tobytes()
        out = bytearray(n)
        for i in range(frames):
            out[i * CD_FRAME:i * CD_FRAME + CD_DATA] = sec[i * CD_DATA:(i + 1) * CD_DATA]
            out[i * CD_FRAME + CD_DATA:(i + 1) * CD_FRAME] = sc[i * CD_SUB:(i + 1) * CD_SUB]
        return bytes(out)
    return dec


CODECS = {b'zlib': lambda c, d, n: _inflate(d, n), b'lzma': lambda c, d, n: _unlzma(d, n),
          b'zstd': lambda c, d, n: _unzstd(d, n), b'huff': _huff, b'flac': _flac,
          b'cdzl': _cd('zlib'), b'cdlz': _cd('lzma'), b'cdzs': _cd('zstd'), b'cdfl': _cd('flac')}


# ---------------------------------------------------------------------------------------------------- ISO 9660
def open_sectors(path):
    if not os.path.isfile(path): raise ImageError('%s is not a file' % path)
    with open(path, 'rb') as f: magic = f.read(8)
    ext = os.path.splitext(path)[1].lower()
    if magic == b'MComprHD': return ChdSectors(path)
    if magic[:4] in (b'CISO', b'ZISO'): return CsoSectors(path)
    if ext == '.cue':
        p, size, skip, start = parse_cue(path); return RawSectors(p, size, skip, start)
    lay = sniff_layout(path)
    if lay is None: raise ImageError('%s is not a disc image this Setup can read (no ISO 9660 file system found)' % os.path.basename(path))
    return RawSectors(path, *lay)


DAMAGE = (struct.error, IndexError, ValueError, EOFError, RecursionError, KeyError, OverflowError, zlib.error, lzma.LZMAError)


def _damaged(path, e):
    return ImageError('%s is damaged or cut short (%s: %s)' % (os.path.basename(path), type(e).__name__, e))


class Image:
    """The ISO 9660 file system of a disc image: files by path (case-insensitive), read in sector runs."""

    def __init__(self, path):
        self.path = path
        try: self.sec = open_sectors(path)
        except DAMAGE as e: raise _damaged(path, e)
        try:
            pvd = None
            for lba in range(16, 32):
                d = self.sec.read(lba, 1)
                if len(d) < SECTOR or d[1:6] != b'CD001': break
                if d[0] == 1: pvd = d; break
                if d[0] == 255: break
            if pvd is None: raise ImageError('%s: no ISO 9660 file system' % os.path.basename(path))
            self.files = {}; self.dirs = []
            r = pvd[156:190]
            self._walk(struct.unpack('<I', r[2:6])[0], struct.unpack('<I', r[10:14])[0], '', 0)
        except DAMAGE as e:
            self.sec.close(); raise _damaged(path, e)
        except Exception:
            self.sec.close(); raise

    def _walk(self, lba, size, prefix, depth):
        if depth > 16: raise ImageError('ISO 9660 directories nest too deep (damaged image?)')
        d = self.sec.read(lba, (size + SECTOR - 1) // SECTOR)
        if len(d) < size: raise ImageError('the image is shorter than its file system says (damaged or cut short?)')
        pos = 0; pend = None
        while pos < size:
            n = d[pos]
            if n == 0: pos = (pos // SECTOR + 1) * SECTOR; continue
            r = d[pos:pos + n]; pos += n
            ext, ln, flags, nl = struct.unpack('<I', r[2:6])[0], struct.unpack('<I', r[10:14])[0], r[25], r[32]
            name = r[33:33 + nl]
            if name in (b'\0', b'\1'): continue
            name = name.decode('latin-1').split(';')[0]
            if name.endswith('.') and not flags & 2: name = name[:-1]
            rel = prefix + name
            if flags & 2: self.dirs.append(rel); self._walk(ext, ln, rel + '/', depth + 1); continue
            if pend and pend[0] == rel: pend[1].append((ext, ln))
            else: pend = (rel, [(ext, ln)]); self.files[rel.lower()] = pend
            if not flags & 0x80: pend = None                           # bit 7: more extents of this file follow

    def lookup(self, rel):
        e = self.files.get(rel.replace('\\', '/').strip('/').lower())
        return e

    def names(self): return sorted(v[0] for v in self.files.values())

    def size(self, rel): return sum(n for _, n in self.lookup(rel)[1])

    def read(self, rel, limit):
        """The first bytes (up to limit) of a small file, e.g. SYSTEM.CNF."""
        try:
            _, ext = self.lookup(rel); lba, n = ext[0]; n = min(n, limit)
            return self.sec.read(lba, (n + SECTOR - 1) // SECTOR)[:n]
        except DAMAGE as e: raise _damaged(self.path, e)

    def read_to(self, rel, dest, progress=None):
        """Write the file to dest in 1 MB runs; progress(bytes) after each run."""
        try: self._read_to(rel, dest, progress)
        except DAMAGE as e: raise _damaged(self.path, e)

    def _read_to(self, rel, dest, progress):
        _, ext = self.lookup(rel)
        with open(dest, 'wb') as o:
            for lba, n in ext:
                done = 0
                while done < n:
                    cnt = min(512, (n - done + SECTOR - 1) // SECTOR)
                    d = self.sec.read(lba + done // SECTOR, cnt)
                    want = min(cnt * SECTOR, n - done)
                    if len(d) < want: raise ImageError('%s: the image ends inside %s (damaged or cut short?)' % (os.path.basename(self.path), rel))
                    o.write(d[:want]); done += want
                    if progress: progress(want)

    def close(self): self.sec.close()


def is_image(path): return os.path.isfile(path)


def probe(path, rel):
    """None if the image opens and holds rel, else the reason (for the Setup window's check of a chosen image)."""
    try:
        im = Image(path)
    except (ImageError, OSError) + DAMAGE as e:
        return str(e) or 'the image cannot be read'
    try:
        return None if im.lookup(rel) else 'no %s in the image' % rel
    finally:
        im.close()


def extract(path, dest, only=None, log=print):
    """Copy the image's files (all, or the case-insensitive paths in `only`) to dest, keeping the image's names.
    Returns the number of files."""
    im = Image(path)
    try:
        want = im.names() if only is None else []
        for rel in only or []:
            e = im.lookup(rel)
            if e is None: raise ImageError('%s: %s is not in the image' % (os.path.basename(path), rel))
            want.append(e[0])
        total = sum(im.size(r) for r in want); seen = [0, 0]

        def prog(n):
            seen[0] += n
            if seen[0] - seen[1] >= 256 << 20 or seen[0] == total:
                seen[1] = seen[0]; log('  %s: %d of %d MB' % (os.path.basename(path), seen[0] >> 20, total >> 20))
        if only is None:
            for d in im.dirs: os.makedirs(os.path.join(dest, *d.split('/')), exist_ok=True)
        for rel in want:
            p = os.path.join(dest, *rel.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
            im.read_to(rel, p, prog)
        return len(want)
    finally:
        im.close()


def main(argv):
    if len(argv) >= 2 and argv[0] == 'ls':
        im = Image(argv[1])
        for n in im.names(): print('%12d  %s' % (im.size(n), n))
        im.close(); return 0
    if len(argv) >= 3 and argv[0] == 'extract':
        print('%d files' % extract(argv[1], argv[2], argv[3:] or None)); return 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
