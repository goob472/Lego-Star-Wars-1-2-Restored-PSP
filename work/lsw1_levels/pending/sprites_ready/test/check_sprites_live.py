r"""Memory-only in-game check of l1sprites.c (LSW1 VU 774 billboards). DRAFT: never run (written without the emulator).
No screenshots, no button presses in the level, normal speed, every wait has a timeout, the emulator is killed at the end.

  tools\venv\Scripts\python.exe work\lsw1_levels\build\test\check_sprites.py [area ...]      default: gungan_a kamino_f
  (copy this file there as check_sprites.py; it also runs from pending\sprites_ready\test)

Needs a build that contains l1sprites.c + hooks_sprites.txt (symbols l1spr_stat, l1spr_last, l1spr_tab, l1spr_n in
work\inject\out_lsw1\blob_symbols.txt) installed in work\testgame\LSW2_LSW1_levels.

Per area: boot (check_level_end.start), warp (NEXT_LEVEL), wait for the load, then
  A. counters (l1spr_stat): 11 frames and 0 static calls and 3 vertices written all advance over 3 s, 4 table meshes ==
     the number of billboard meshes in the area's .psc, 2 ext installs > 0, 5 / 6 / 8 (overflow, ext out of range,
     billboard without a fresh list) == 0.
  B. snapshot with the CPU paused (cpu.stepping / cpu.resume): for every static billboard block whose matrix copy k
     ends in the hook's JUMP: ext slot = BASE, VADDR(buffer k), RET; and when the slot's frame stamp (ext word 3) is the
     frame of the last static fill of parity k (l1spr_last[k][0]), buffer k must hold exactly the VU 774 corners for
     that fill's VU mem 22 (l1spr_last[k][1..2]) and the block's matrix pb+0x80 ("strict" blocks).
  C. the camera yaw is changed by moving player 1 through memory (teleport, a few metres, four directions tried);
     second snapshot: strict blocks again exact, and every block that was strict in both snapshots has different
     corner positions (the facing vector r moved).
PASS = A and B and C. INCONCLUSIVE (exit 2) when no billboard was visible or the camera yaw could not be changed.
Dynamic blocks (t48 = 4, special objects) are only reported: counters 1 / 7 / 9 and whether their buffers left the
file state; their matrix is the special object's, not the block's.
UNVERIFIED: memory.read while the CPU is stepping, and that a teleport of a few metres turns the camera in these areas.
"""
import glob, json, math, os, struct, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE
while not os.path.exists(os.path.join(ROOT, 'tools', 'inject.py')):
    up = os.path.dirname(ROOT)
    if up == ROOT: raise SystemExit('project root not found')
    ROOT = up
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'tools'))
import check_level_end as C                                             # noqa: E402
lt = C.lt

MAGIC = 0x42423149
CAM = 0x002dbda0                      # GAMEL1G_camera (16 floats; row 2 x/z = floats 8 and 10)
MAXBLOCKS = 48                        # static blocks examined per snapshot
MAXSPR = 48                           # sprites compared per block
OUT = os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test', 'check_sprites.jsonl')


def log(**kw):
    kw['t'] = time.strftime('%H:%M:%S'); line = json.dumps(kw); print(line, flush=True)
    try: open(OUT, 'a').write(line + '\n')
    except OSError: pass


def syms():
    S = {}
    for ln in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')):
        w = ln.split()
        if len(w) == 2: S[w[1]] = int(w[0], 16)
    miss = [n for n in ('l1spr_stat', 'l1spr_last', 'l1spr_tab', 'l1spr_n') if n not in S]
    if miss: raise SystemExit('symbols missing (l1sprites.c not in this build?): %s' % miss)
    return S


def psc_meshes(area):
    """billboard meshes (table entries) and static / dynamic instance counts in the area's installed .psc"""
    ps = glob.glob(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'lsw1', 'psc', area + '.psc'))
    if not ps: return None
    b = open(ps[0], 'rb').read(); p = 16; d = None
    while p + 8 <= len(b):
        tag = b[p:p + 4]; sz = struct.unpack_from('<I', b, p + 4)[0]
        if not tag.isalnum() or sz < 8: break
        if tag == b'DISP': d = b[p:p + sz]; break
        p += sz
    if d is None: return None
    n = 0; i = d.find(struct.pack('<I', MAGIC))
    while i >= 0:
        if i % 16 == 0 and i >= 0xc0 and struct.unpack_from('<I', d, i - 0xc0)[0] >> 24 == 0x10:
            n += struct.unpack_from('<I', d, i + 8)[0]
        i = d.find(struct.pack('<I', MAGIC), i + 4)
    return n


def corners(P, w, h, r, first, dyf):
    """l1s_fill / gen_disp.sprite774_corners: ST 00 10 01 11; returns (corners, r.y * w of the VU call's first sprite)"""
    rx, ry, rz = r[0] * w, r[1] * w, r[2] * w
    if first:
        dyf = ry
        ys = (P[1] - ry + h, P[1] + ry + h, P[1] - ry - h, P[1] + ry - h)
    else:
        ys = (P[1] + h, P[1] + h, P[1] - dyf - h, P[1] + dyf - h)
    xs = (P[0] - rx, P[0] + rx, P[0] - rx, P[0] + rx); zs = (P[2] - rz, P[2] + rz, P[2] - rz, P[2] + rz)
    return [(xs[i], ys[i], zs[i]) for i in range(4)], dyf


def paused(f, fn, timeout=20):
    """run fn() with the emulated CPU stopped; always resumes"""
    f.pausing = True
    try:
        f.call('cpu.stepping')
        t0 = time.time()
        while time.time() - t0 < timeout and not f.call('cpu.status').get('stepping'): time.sleep(0.05)
        return fn()
    finally:
        try: f._send('cpu.resume', {})
        except Exception as e: log(event='resume failed', err=str(e)[:120])
        time.sleep(0.3); f.pausing = False


def snapshot(f, S):
    """-> dict(stat, cam, blocks: {table index: dict}), read while paused"""
    U = lambda b, o: struct.unpack_from('<I', b, o)[0]
    I = lambda b, o: struct.unpack_from('<i', b, o)[0]
    stat = struct.unpack('<12I', f.read(S['l1spr_stat'], 48))
    last = struct.unpack('<6I', f.read(S['l1spr_last'], 24))
    last = [(last[3 * k], struct.unpack('<f', struct.pack('<I', last[3 * k + 1]))[0],
             struct.unpack('<f', struct.pack('<I', last[3 * k + 2]))[0]) for k in (0, 1)]
    cam = struct.unpack('<16f', f.read(CAM, 64))
    n = min(f.read_u32(S['l1spr_n']), 512)
    tab = f.read(S['l1spr_tab'], 12 * n) if n else b''
    out = dict(stat=stat, last=last, cam=(cam[8], cam[10]), n=n, blocks={}, dyn=0, dyn_changed=0)
    seen = set(); nst = 0
    for i in range(n):
        mesh, e, dd = struct.unpack_from('<3I', tab, 12 * i)
        pb = dd - 0xc0
        if pb in seen: continue
        seen.add(pb)
        if not 0x08800000 <= pb < 0x0a000000: continue
        blk = f.read(pb - 0x20, 0x110); o = 0x20                      # ext A/B in front, block, descriptor, ext behind
        if U(blk, o + 0xc0) != MAGIC: continue
        ent = f.read(e, 48)
        A = e + 4 + I(ent, 4); B = e + 8 + I(ent, 8); ns, prog = struct.unpack_from('<2I', ent, 12)
        rp = e + 20 + I(ent, 20); cen = struct.unpack_from('<3f', ent, 24); inv = struct.unpack_from('<3f', ent, 36)
        inst = []
        for k, cp in ((0, 8), (1, 0x40)):
            j = U(blk, o + cp + 0x34)
            if j >> 24 == 0x08: inst.append((k, (((pb + 0x40) >> 24) << 24) | (j & 0xffffff)))
        if not inst:                                                   # dynamic (or never visible): report only
            out['dyn'] += 1
            continue
        if nst >= MAXBLOCKS or prog != 774 or not ns: continue
        nst += 1
        M = struct.unpack_from('<16f', blk, o + 0x80)
        m = min(ns, MAXSPR)
        recs = f.read(rp, 24 * m)
        b = dict(pb=pb, ns=ns, copies={}, bad=[])
        for k, ext in inst:
            if not pb - 0x20 <= ext <= pb + 0xe0: b['bad'].append('copy %d JUMP target %#x' % (k, ext)); continue
            bw, vw, rw, stamp = struct.unpack_from('<4I', blk, ext - (pb - 0x20))
            want = B if k else A
            if bw != (0x10000000 | ((want >> 24) & 0xff) << 16) or vw != (0x01000000 | (want & 0xffffff)) or rw != 0x0b000000:
                b['bad'].append('copy %d ext words %08x %08x %08x' % (k, bw, vw, rw)); continue
            vb = f.read(want, 80 * m)
            got = [struct.unpack_from('<3f', vb, 20 * q + 8) for q in range(4 * m)]
            # observed facing vector from the first sprite: (C1 - C0) / (2 w), object space
            w0 = struct.unpack_from('<f', recs, 12)[0]
            c0 = [got[0][a] / inv[a] + cen[a] for a in range(3)]; c1 = [got[1][a] / inv[a] + cen[a] for a in range(3)]
            robs = [(c1[a] - c0[a]) / (2 * w0) for a in range(3)] if w0 else [0.0, 0.0, 0.0]
            cp = dict(stamp=stamp, robs=robs, strict=None)
            if abs(math.sqrt(sum(q * q for q in robs)) - 1.0) > 2e-3: b['bad'].append('copy %d |r| = %r' % (k, robs))
            if stamp == last[k][0]:                                    # filled in the last static pass of this parity
                cx, cz = last[k][1], last[k][2]
                r = [M[a * 4] * cx + M[a * 4 + 2] * cz for a in range(3)]
                l = math.sqrt(sum(q * q for q in r)) or 1.0; r = [q / l for q in r]
                dyf = 0.0; ok = True
                for s_ in range(m):
                    P = struct.unpack_from('<3f', recs, 24 * s_); w, h = struct.unpack_from('<2f', recs, 24 * s_ + 12)
                    cs, dyf = corners(P, w, h, r, U(recs, 24 * s_ + 20) & 1, dyf)
                    for c_, g_ in zip(cs, got[4 * s_:4 * s_ + 4]):
                        exp = [(c_[a] - cen[a]) * inv[a] for a in range(3)]
                        if max(abs(exp[a] - g_[a]) for a in range(3)) > 2e-5 * (1 + max(abs(t) for t in exp)): ok = False
                cp['strict'] = ok
                if not ok: b['bad'].append('copy %d corners differ from VU 774 for its own fill' % k)
            b['copies'][k] = cp
        out['blocks'][i] = b
    return out


def summary(sn):
    st = [c['strict'] for b in sn['blocks'].values() for c in b['copies'].values()]
    return dict(blocks=len(sn['blocks']), strict_ok=st.count(True), strict_bad=st.count(False), stale=st.count(None),
                bad=sum(len(b['bad']) for b in sn['blocks'].values()), dyn_blocks=sn['dyn'])


def yaw(cam): return math.atan2(cam[0], cam[1])


def turn_camera(f, y0, timeout=40):
    """move player 1 through memory until the camera's row 2 has turned by > 0.05 rad and is still. -> new yaw or None"""
    p = f.player()
    if p < 0x08800000: return None
    x, y, z = struct.unpack('<3f', f.read(p + 0x6c, 12)); t0 = time.time()
    for dx, dz in ((4.0, 0.0), (-4.0, 0.0), (0.0, 4.0), (0.0, -4.0), (8.0, 8.0), (-8.0, -8.0)):
        if time.time() - t0 > timeout: break
        try: f.teleport(x + dx, y + 0.3, z + dz, hold=0.6)
        except Exception as e: log(event='teleport failed', err=str(e)[:120]); return None
        time.sleep(2.5)
        c = struct.unpack('<16f', f.read(CAM, 64)); y1 = yaw((c[8], c[10]))
        d = abs((y1 - y0 + math.pi) % (2 * math.pi) - math.pi)
        if d > 0.05: return y1
    return None


def run(area, S):
    aid = C.AREA[area]['id']; want_meshes = psc_meshes(area)
    f = C.start()
    try:
        f.write_u32(lt.NEXT_LEVEL, aid)
        if not lt.wait_area(f, aid, 150, presses_max=0):
            log(area=area, result='PRECONDITION FAILED', now=lt.area(f)); return 2
        t0 = time.time()
        while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
        if lt.area(f) != aid: log(area=area, result='PRECONDITION FAILED', why='load did not finish'); return 2
        time.sleep(6)
        s0 = struct.unpack('<12I', f.read(S['l1spr_stat'], 48)); time.sleep(3)
        s1 = struct.unpack('<12I', f.read(S['l1spr_stat'], 48))
        log(area=area, stat0=s0, stat1=s1, psc_meshes=want_meshes)
        fail = []; inconclusive = []
        if s1[11] <= s0[11]: fail.append('hook 0x14280 not running (stat 11)')
        if want_meshes is not None and s1[4] != want_meshes: fail.append('table meshes %d != %s in the .psc' % (s1[4], want_meshes))
        if s1[5] or s1[6] or s1[8]: fail.append('error counters 5/6/8 = %d/%d/%d' % (s1[5], s1[6], s1[8]))
        if s1[0] <= s0[0] or s1[3] <= s0[3]: inconclusive.append('no static billboard visible (stat 0 / 3 do not advance)')
        elif not s1[2]: fail.append('static fills but no ext install (stat 2)')
        a = paused(f, lambda: snapshot(f, S)); sa = summary(a)
        log(area=area, snapshot=1, cam=a['cam'], **sa)
        for i, b in list(a['blocks'].items())[:6]:
            for m in b['bad'][:3]: log(area=area, snapshot=1, block='%#x' % b['pb'], bad=m)
        if sa['bad']: fail.append('snapshot 1: %d block errors' % sa['bad'])
        if not sa['strict_ok']: inconclusive.append('snapshot 1: no block filled in the last frame of its parity')
        y1 = turn_camera(f, yaw(a['cam']))
        if y1 is None: inconclusive.append('camera yaw did not change after moving player 1')
        else:
            time.sleep(1.0)
            b = paused(f, lambda: snapshot(f, S)); sb = summary(b)
            log(area=area, snapshot=2, cam=b['cam'], **sb)
            if sb['bad']: fail.append('snapshot 2: %d block errors' % sb['bad'])
            moved = same = 0
            for i, ba in a['blocks'].items():
                bb = b['blocks'].get(i)
                if not bb: continue
                ra = [c['robs'] for c in ba['copies'].values() if c['strict']]
                rb = [c['robs'] for c in bb['copies'].values() if c['strict']]
                if not ra or not rb: continue
                if max(abs(ra[0][q] - rb[0][q]) for q in range(3)) > 1e-3: moved += 1
                else: same += 1
            log(area=area, yaw0=round(yaw(a['cam']), 4), yaw1=round(y1, 4), moved=moved, unmoved=same)
            if same: fail.append('%d blocks kept their corner positions although the camera turned' % same)
            if not moved and not same: inconclusive.append('no block was strict in both snapshots')
        s2 = struct.unpack('<12I', f.read(S['l1spr_stat'], 48))
        log(area=area, stat_end=s2, dynamic_appends=s2[1] - s0[1], reuse_cancelled=s2[7], through_3ed4c=s2[9])
        if s2[5] or s2[6] or s2[8]: fail.append('error counters 5/6/8 at the end = %d/%d/%d' % (s2[5], s2[6], s2[8]))
        if lt.area(f) != aid: inconclusive.append('area changed during the test (now %s)' % lt.area(f))
        res = 'FAIL' if fail else ('INCONCLUSIVE' if inconclusive else 'PASS')
        log(area=area, result=res, fail=fail, inconclusive=inconclusive)
        return 1 if fail else (2 if inconclusive else 0)
    finally:
        os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')


def main():
    S = syms()
    areas = [a.lower() for a in sys.argv[1:]] or ['gungan_a', 'kamino_f']
    res = []
    try:
        for a in areas:
            if a not in C.AREA: log(area=a, result='unknown area'); res.append(2); continue
            try: res.append(run(a, S))
            except Exception as e: log(area=a, result='ERROR', err=str(e)[:300]); res.append(2)
    finally:
        os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
    rc = 1 if 1 in res else (2 if 2 in res else 0)
    print('RESULT', {0: 'PASS', 1: 'FAIL', 2: 'INCONCLUSIVE'}[rc])
    return rc


if __name__ == '__main__':
    sys.exit(main())
