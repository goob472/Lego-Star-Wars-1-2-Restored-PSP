r"""Host test of l1sprites.c against a generated scene (no emulator).

  python -I run_test.py SCENE.psc EXE [cam8 cam10 ...]

For each camera (row-2 x/z pairs) and both parities, runs the 32-bit harness (l1spr_host.c) on the scene's DISP and checks,
by walking what the GE would execute:
  static block:  matrix copy k (pb+8 / pb+0x40) ends in JUMP -> ext slot (16 MB of pb+0x40) = BASE, VADDR(buffer k), RET
  dynamic block: the fake 0x33600 list's RET became BASE, VADDR(buffer parity), RET, list pointer advanced by 8
  mesh:          after the load handler zeroes the misaligned dummy strip, its PRIMs read 4 x n vertices from VADDR:
                 positions = VU 774 corners (gen_disp.sprite774_corners with r from the camera, computed here
                 independently in double precision), uv and colour unchanged; the other buffer is untouched.
"""
import os, sys, struct, math, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import gen_disp as G                       # noqa: E402
from nu20 import chunks                    # noqa: E402

U = lambda b, o: struct.unpack_from('<I', b, o)[0]
S = lambda b, o: struct.unpack_from('<i', b, o)[0]
f32 = lambda x: struct.unpack('<f', struct.pack('<f', x))[0]
ATAN = [int(x) for x in open(os.path.join(ROOT, 'work', 'lsw1_levels', 'src', 'l1gloss_atan.h')).read()
        .split('{', 1)[1].split('}', 1)[0].replace('\n', ' ').split(',') if x.strip()]


def atan(p1, p2):                          # FUN_0010d048
    T = ATAN
    if p1 == 0: return 0x8000 if p2 < 0 else 0
    if p2 == 0: return 0xc000 if p1 < 0 else 0x4000
    def q(a, b): return 0x4000 - T[int(f32(f32(b * 512) / a))] if b < a else T[int(f32(f32(a * 512) / b))]
    if p1 < 0:
        p1 = -p1
        if p2 < 0: return (q(p1, -p2) & 0xffff) + 0x8000
        return -(q(p1, p2) & 0xffff)
    if p2 < 0: return 0x8000 - (q(p1, -p2) & 0xffff)
    return q(p1, p2) & 0xffff


def sint(i): return f32(math.sin(f32(i * f32(0.0001917476))))


def cam_c(c8, c10):                        # FUN_00163f58 x / z
    a = atan(-c8, -c10)
    def lowbyte(v, b):
        u = struct.unpack('<I', struct.pack('<f', v))[0]
        return struct.unpack('<f', struct.pack('<I', (u & ~0xff) | (int(b) & 0xff)))[0]
    x = lowbyte(sint(((a + 0x4000) >> 1) & 0x7fff), int(sint(((a + 0x2000) >> 1) & 0x7fff) * 64 + 96))
    z = lowbyte(-sint((a >> 1) & 0x7fff), int(sint(((a + 0x6000) >> 1) & 0x7fff) * 64 + 96))
    return x, z


def run(psc, exe, c8, c10, par, tmp):
    pb = open(psc, 'rb').read(); cm = {t: (p, s) for t, p, s in chunks(pb)[0]}
    dp, ds = cm['DISP']; d0 = pb[dp:dp + ds]
    fi = os.path.join(tmp, 'disp.bin'); fo = os.path.join(tmp, 'out.bin')
    open(fi, 'wb').write(d0)
    out = subprocess.run([exe, fi, fo, repr(c8), repr(c10), str(par)], capture_output=True, text=True, check=True).stdout
    d = open(fo, 'rb').read()
    base = None; blocks = []; stat = None; dyn = {}
    for ln in out.splitlines():
        w = ln.split()
        if w[0] == 'base': base = int(w[1])
        elif w[0] == 'static': blocks.append(('s', int(w[1]), int(w[2]) - base))
        elif w[0] == 'dynamic': blocks.append(('d', int(w[1]), int(w[2]) - base)); dyn[int(w[2]) - base] = w
        elif w[0] == 'dynlist': dyn[blocks[-1][2]] = [int(x) for x in w[1:]]
        elif w[0] == 'stat': stat = [int(x) for x in w[1:]]
    cx, cz = cam_c(c8, c10)
    err = []; nv = 0
    vsz = 20
    for kind, ii, pbo in blocks:
        T = pbo + 0xc4 + S(d, pbo + 0xc4); n = U(d, pbo + 0xc8)
        M = struct.unpack_from('<16f', d, pbo + 0x80)
        k = par
        if kind == 's':
            cp = pbo + (0x40 if k else 8)
            j = U(d, cp + 0x34)
            if j >> 24 != 0x08: err.append((ii, 'copy does not end in JUMP', hex(j))); continue
            ext = (((pbo + 0x40 + base) >> 24) << 24 | (j & 0xffffff)) - base
            if not (ext in (pbo + 0xd0 + 16 * k, pbo - 0x20 + 16 * k)): err.append((ii, 'JUMP target', ext - pbo)); continue
            bw, vw, rw = struct.unpack_from('<3I', d, ext)
            va = (((bw >> 16) & 0xff) << 24 | (vw & 0xffffff)) - base
            if bw >> 24 != 0x10 or vw >> 24 != 0x01 or rw != 0x0b000000: err.append((ii, 'ext words', hex(bw), hex(vw), hex(rw)))
            ents = [0] if n else []
            if n != 1: err.append((ii, 'static block with %d sprite meshes' % n))
        else:
            L = dyn[pbo]
            if L[2] != 0x0b000000 or L[0] >> 24 != 0x10 or L[1] >> 24 != 0x01 or L[3] != 64: err.append((ii, 'dyn list', L))
            va = (((L[0] >> 16) & 0xff) << 24 | (L[1] & 0xffffff)) - base
            ents = [0]
        for e in ents:
            q = T + 48 * e
            mo = q + S(d, q); A = q + 4 + S(d, q + 4); B = q + 8 + S(d, q + 8)
            ns, prog = struct.unpack_from('<2I', d, q + 12); rp = q + 20 + S(d, q + 20)
            cen = struct.unpack_from('<3f', d, q + 24); inv = struct.unpack_from('<3f', d, q + 36)
            want = B if k else A; other = A if k else B
            if va != want: err.append((ii, 'VADDR is not buffer %s' % 'AB'[k], va, want)); continue
            if d[other:other + 80 * ns] != d0[other:other + 80 * ns]: err.append((ii, 'other buffer written'))
            # mesh as the GE runs it: dummy BASE/VADDR/PRIM zeroed, then PRIMs from VADDR
            j = mo + 4; first = True; pos = va; got = []
            while True:
                x = U(d, j); j += 4; c = x >> 24
                if c == 0x0b: break
                if c == 0x01:
                    if first: first = False; j += 4; continue      # zeroed by 0x34b80 (misaligned)
                    err.append((ii, 'VADDR inside the sprite mesh')); break
                if c == 0x04:
                    cnt = x & 0xffff
                    got.append([struct.unpack_from('<3f', d, pos + i * vsz + 8) for i in range(cnt)]); pos += cnt * vsz
            if len(got) != ns or any(len(g) != 4 for g in got): err.append((ii, 'PRIMs', len(got), ns)); continue
            if prog != 774: continue
            r = G.sprite_r(M, (cx, 0.0, cz, 0.0)); w0 = None
            for s_ in range(ns):
                P = struct.unpack_from('<3f', d, rp + 24 * s_); w, h = struct.unpack_from('<2f', d, rp + 24 * s_ + 12)
                fl = U(d, rp + 24 * s_ + 20) & 1
                if fl: w0 = w
                cs = G.sprite774_corners(P, w, h, r, fl, w0 if w0 is not None else w)
                for c_, g_ in zip(cs, got[s_]):
                    exp = [(c_[i] - cen[i]) * inv[i] for i in range(3)]
                    if max(abs(exp[i] - g_[i]) for i in range(3)) > 2e-5 * (1 + max(abs(t) for t in exp)):
                        err.append((ii, 'corner', s_, exp, g_)); break
                nv += 4
            # uv / colour untouched
            for i in range(4 * ns):
                if d[va + i * vsz:va + i * vsz + 8] != d0[va + i * vsz:va + i * vsz + 8]: err.append((ii, 'uv/colour changed')); break
    return blocks, nv, err, stat


def main():
    psc, exe = sys.argv[1], sys.argv[2]
    cams = [float(x) for x in sys.argv[3:]] or [0.0, 1.0, 0.6, -0.8, -0.99, 0.1, -0.3, -0.95, 0.7071, 0.7071]
    cams = [f32(x) for x in cams]          # the game's camera is float: (0.7071, 0.7071) as doubles picked atan entry 511, the C code 512
    tot = 0; bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(0, len(cams), 2):
            for par in (0, 1):
                blocks, nv, err, stat = run(psc, exe, cams[i], cams[i + 1], par, tmp)
                tot += nv; bad += len(err)
                nd = sum(b[0] == 'd' for b in blocks)
                # stat: 1 dynamic appends = every dynamic block, 7 reuse cancelled = the even table entries,
                # 9 through l1spr_dynclip_pre = the odd ones, 5 / 6 / 8 must stay 0
                if stat[1] != nd or stat[7] + stat[9] != nd or stat[5] or stat[6] or stat[8]: err.append(('stat', stat)); bad += 1
                print('cam (%g, %g) parity %d: %d blocks (%d static, %d dynamic), %d vertices checked, %d errors, stat %s'
                      % (cams[i], cams[i + 1], par, len(blocks), sum(b[0] == 's' for b in blocks),
                         sum(b[0] == 'd' for b in blocks), nv, len(err), stat))
                for e in err[:8]: print('   ', e)
    print('TOTAL vertices %d, errors %d -> %s' % (tot, bad, 'PASS' if not bad and tot else 'FAIL'))
    sys.exit(1 if bad or not tot else 0)


if __name__ == '__main__':
    main()
