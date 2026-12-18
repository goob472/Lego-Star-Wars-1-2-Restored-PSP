r"""Test of tools/discimg.py (#19): every image format gives the same files as the extracted disc folder.

    python tools/check_discimg.py make  --lsw2-psp DIR --lsw2-ps2 DIR --lsw1-ps2 DIR --tmp DIR [--lsw1-iso FILE]
    python tools/check_discimg.py check --lsw2-psp DIR --lsw2-ps2 DIR --lsw1-ps2 DIR --tmp DIR

make writes test images of the player's three discs into --tmp (never into the repository):
  <slot>.iso           ISO 9660 (tools/mkiso.py), or --lsw1-iso, a real dump of the LSW1 disc
  <slot>.cso           CISO v1 (written here: raw deflate, 2048-byte blocks)
  <slot>_m2.cue/.bin   raw CD track MODE2/2352 (sync, header, XA subheader, user data, zero EDC/ECC); <slot>_m1: MODE1/2352
  <slot>_m2.bin        the same .bin alone (its layout found from the ISO 9660 header)
  <slot>.chd           chdman createdvd (its default codecs: lzma, zlib, huff, flac)
  <slot>_cd.chd        chdman createcd from the MODE2 cue (cdlz, cdzl, cdfl); <slot>_cd1.chd from the MODE1 cue
  lsw1_ps2_<codec>.chd chdman createdvd -c <codec> for zlib, lzma, huff, flac, zstd, none (one codec each)
chdman (MAME) is needed only to make the CHDs; the Setup reads them without it. CD images are made for the LSW1 disc only (it fits
a CD; LSW2 PS2 is a DVD), CSO for the PSP disc only, and every slot gets an .iso and a .chd.
check extracts from every image the files the Setup reads (the whole PSP disc; SLUS + GAME.DAT of a PS2 disc) and
compares each with the folder's file by SHA-256. Prints PASS / WRONG per image and RESULT.
"""
import argparse
import glob
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import discimg   # noqa: E402
import mkiso     # noqa: E402

ONLY = {'lsw2_psp': None, 'lsw2_ps2': ['SLUS_214.09', 'game.dat'], 'lsw1_ps2': ['SLUS_210.83', 'GAME.DAT']}


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 24), b''): h.update(b)
    return h.hexdigest()


def write_cso(iso, out):
    n = os.path.getsize(iso) // 2048
    with open(iso, 'rb') as f, open(out, 'wb') as o:
        o.write(b'CISO' + struct.pack('<IQIBBH', 24, n * 2048, 2048, 1, 0, 0))
        o.write(bytes(4 * (n + 1))); idx = []; pos = 24 + 4 * (n + 1)
        for _ in range(n):
            d = f.read(2048); c = zlib.compressobj(6, zlib.DEFLATED, -15); z = c.compress(d) + c.flush()
            if len(z) >= 2048: idx.append(pos | 0x80000000); o.write(d); pos += 2048
            else: idx.append(pos); o.write(z); pos += len(z)
        idx.append(pos); o.seek(24); o.write(struct.pack('<%dI' % (n + 1), *idx))


def bcd(v): return ((v // 10) << 4) | (v % 10)


def write_bin(iso, out, mode):
    """raw sectors with a valid sync header and P/Q ECC (discimg.ecc_fill), as a real dump has, so that chdman strips
    the ECC of every sector as it does for a real disc (the EDC stays zero: chdman checks only the ECC)"""
    import numpy as np
    with open(iso, 'rb') as f, open(out, 'wb') as o:
        lba = 0
        for d in iter(lambda: f.read(2048 * 4096), b''):
            n = len(d) // 2048; a = np.zeros((n, 2352), np.uint8)
            for i in range(n):
                m, r = divmod(lba + i + 150, 75 * 60); s, fr = divmod(r, 75)
                a[i, 12:16] = (bcd(m), bcd(s), bcd(fr), mode)
            u = np.frombuffer(d, np.uint8).reshape(n, 2048)
            if mode == 1: a[:, 16:2064] = u
            else: a[:, 16:24] = (0, 0, 8, 0, 0, 0, 8, 0); a[:, 24:2072] = u
            discimg.ecc_fill(np, a); o.write(a.tobytes()); lba += n
    cue = os.path.splitext(out)[0] + '.cue'
    open(cue, 'w').write('FILE "%s" BINARY\n  TRACK 01 MODE%d/2352\n    INDEX 01 00:00:00\n' % (os.path.basename(out), mode))
    return cue


def make(a):
    os.makedirs(a.tmp, exist_ok=True)
    chd = shutil.which('chdman')
    for k in ONLY:
        iso = os.path.join(a.tmp, k + '.iso')
        if k == 'lsw1_ps2' and a.lsw1_iso:
            if not os.path.exists(iso): os.symlink(os.path.abspath(a.lsw1_iso), iso)
        elif not os.path.exists(iso):
            print('make', iso, flush=True); mkiso.make(getattr(a, k), iso)
        if k == 'lsw2_psp' and not os.path.exists(iso[:-4] + '.cso'):
            print('make cso', flush=True); write_cso(iso, iso[:-4] + '.cso')
        cues = {}
        if k == 'lsw1_ps2':                                            # CD-sized: LSW2 PS2 is a DVD
            for m in (2, 1):
                b = os.path.join(a.tmp, '%s_m%d.bin' % (k, m))
                cues[m] = b[:-4] + '.cue'
                if not os.path.exists(b): print('make', b, flush=True); write_bin(iso, b, m)
        if not chd: print('no chdman: CHDs skipped'); continue
        jobs = [('createdvd', iso, k + '.chd', [])]
        if cues: jobs += [('createcd', cues[2], k + '_cd.chd', []), ('createcd', cues[1], k + '_cd1.chd', [])]
        if k == 'lsw1_ps2': jobs += [('createdvd', iso, '%s_%s.chd' % (k, c), ['-c', c]) for c in ('zlib', 'lzma', 'huff', 'flac', 'zstd', 'none')]
        for cmd, src, name, extra in jobs:
            o = os.path.join(a.tmp, name)
            if os.path.exists(o): continue
            print('make', o, flush=True)
            subprocess.run([chd, cmd, '-i', src, '-o', o] + extra, check=True, capture_output=True)


def images(tmp, k):
    out = []
    for p in sorted(glob.glob(os.path.join(tmp, k + '*'))):
        if p.endswith(('.iso', '.cso', '.cue', '.chd')) or (p.endswith('_m2.bin')): out.append(p)
    return out


def check(a):
    bad = 0; n = 0
    want = {}
    for k, only in ONLY.items():
        root = getattr(a, k)
        rels = only or [os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/') for d, _, fs in os.walk(root) for f in fs]
        want[k] = {r.lower(): sha(os.path.join(root, r)) for r in rels}
        for img in images(a.tmp, k):
            n += 1; t = time.time()
            d = tempfile.mkdtemp(dir=a.tmp, prefix='x_')
            try:
                discimg.extract(img, d, only, log=lambda m: None)
                got = {os.path.relpath(os.path.join(dp, f), d).replace(os.sep, '/').lower(): os.path.join(dp, f)
                       for dp, _, fs in os.walk(d) for f in fs}
                diff = sorted(r for r in set(want[k]) | set(got) if r not in got or r not in want[k] or sha(got[r]) != want[k][r])
            except Exception as e:
                diff = ['%s: %s' % (type(e).__name__, e)]
            finally:
                shutil.rmtree(d, ignore_errors=True)
            print('%-5s %-28s %3d files  %5.0f s  %s' % ('PASS' if not diff else 'WRONG', os.path.basename(img), len(want[k]),
                                                       time.time() - t, ', '.join(diff[:5])), flush=True)
            bad += bool(diff)
    print('RESULT: %s (%d of %d images)' % ('PASS' if not bad and n else 'FAIL', n - bad, n))
    return 1 if bad or not n else 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('what', choices=('make', 'check'))
    for x in ('--lsw2-psp', '--lsw2-ps2', '--lsw1-ps2', '--tmp'): ap.add_argument(x, required=True)
    ap.add_argument('--lsw1-iso')
    a = ap.parse_args()
    if a.what == 'make': make(a); return 0
    return check(a)


if __name__ == '__main__':
    sys.exit(main())
