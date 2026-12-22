"""Issue #182: young Anakin's jump into and out of a vent (LSW1 class slots 48 / 49 in the vent state, jumpdowntube /
jumpoutoftube), instead of the crawl. PASS/FAIL from memory.

Retake_D: player 1 is made young Anakin (player slot 0x2498dc, +0x20c bit 0x80, player 1's pad at +0xbb0), stands at a vent end (teleport record, area +0x1a8, spline
points at +0 -> +8; one no object holds shut, +0x10 = 0) and presses circle (the request, +0xbb0 -> +8 & 0x20). In the vent state 0x0f (+0xd7d) the walk in (+0xd74 0) plays the
action his "jumpdowntube" block has, the walk out (+0xd74 1) the one "jumpoutoftube" has, never the crawl (30); he
comes back to state -1 at the far end. Then young Boba's set-up (his jump-in under an extra_ action, 124) back
through the same vent. (src/lsw1_moves.c lsw1_vent_in / lsw1_vent_out.)
  LT_GAME=<iso> LT_SYMBOLS=<work>/.../blob_symbols.txt tools/venv-mac/bin/python work/lsw1_levels/build/test/check_vent_182.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
SYM = os.environ.get('LT_SYMBOLS') or os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(SYM) if len(l.split()) == 2}
lt.fast.SYMBOLS = SYM
G = lambda x: x + 0x08804000
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-60s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    s8 = lambda a: struct.unpack('<b', f.read(a, 1))[0]
    fl3 = lambda a: struct.unpack('<3f', f.read(a, 12))

    def go(area):
        lv = next(l for l in C.man['levels'] if area in l['areas']); hub = U(G(0x2498dc))
        for k in range(900):
            f.write_u32(G(S['from_diner']), lv['id'])
            if k % 120 == 0: f.write_u32(lt.NEXT_LEVEL, area)
            if lt.area(f) == area: break
            f.wait_frames(5)
        for k in range(200):
            p = U(G(0x2498dc))
            if 0x08800000 < p != hub: break
            f.wait_frames(30)
        f.wait_frames(240)

    def actions(c):
        """{animation name: action} of the character's loaded animations (as 0xe1b20 reads them)"""
        out, st = {}, U(c + 0x64)
        e = U(st + 0x10) if st else 0
        while e and U(e):
            out[C.cstr(f, U(e), 32).lower()] = s16(e + 4); e += 68
        return out

    go(next(a['id'] for a in C.man['areas'] if a['name'].lower() == 'retake_d'))
    base, n = U(G(0x25c558)), U(G(0x25de9c))
    boy = None
    for i in range(min(n, 64)):
        c = base + i * 0xf68
        if U(c + 0x20c) & 1 and 'jumpdowntube' in actions(c): boy = c; break
    check('Retake_D has young Anakin with jumpdowntube loaded', boy, boy=hex(boy or 0))
    acts = actions(boy); a_in, a_out = acts.get('jumpdowntube'), acts.get('jumpoutoftube')
    check('his blocks: jumpdowntube / jumpoutoftube actions', a_in is not None and a_out is not None and a_in != a_out,
          a_in=a_in, a_out=a_out)
    old = U(G(0x2498dc))                                            # test assist: player 1 controls him
    f.write_u32(old + 0x20c, U(old + 0x20c) & ~0x80); f.write_u32(boy + 0x20c, U(boy + 0x20c) | 0x80)
    f.write_u32(boy + 0xbb0, U(old + 0xbb0))                       # and reads player 1's pad
    f.write_u32(G(0x2498dc), boy); f.wait_frames(30)
    q = fl3(boy + 0x6c); f.stick(1, 0); f.wait_frames(40); f.stick(0, 0); f.wait_frames(20); q2 = fl3(boy + 0x6c)
    check('player 1 controls young Anakin', abs(q2[0] - q[0]) + abs(q2[2] - q[2]) > 0.05, moved=[round(q2[k] - q[k], 2) for k in (0, 2)])
    area = U(lt.CUR_AREA); recs, nrec = U(area + 0x1a8), U(area + 0x1ac)
    check('the area has vents', recs and nrec, n=nrec)
    rec = next(recs + 0xbc * i for i in range(nrec) if not U(recs + 0xbc * i + 0x10))   # a vent no object holds shut
    pts = U(U(rec) + 8)
    seq, states = [], set()
    for end, button in ((0, 'circle'), (3, 'circle')):
        p0 = fl3(pts + 12 * end)
        for _ in range(3):                                          # standing on the end's floor, under the end point
            f.teleport(p0[0], p0[1] - 0.11, p0[2], hold=0.3); f.wait_frames(20)
            if s8(boy + 0xd7d) == -1: break
        m = fl3(boy + 0x90)
        print('  end %d %s: centre %s, end point %s, distance %.3f, lock %d, state %d' % (end, button, [round(x, 2) for x in m],
              [round(x, 2) for x in p0], sum((m[k] - p0[k]) ** 2 for k in range(3)) ** .5, f.read(rec + 0xf, 1)[0], s8(boy + 0xd7d)), flush=True)
        f.press(button)
        for k in range(600):
            st = s8(boy + 0xd7d); states.add(st)
            row = (st, f.read(boy + 0xd73, 1)[0], f.read(boy + 0xd74, 1)[0], s16(boy + 0x4e))
            if st == 0xf and (not seq or seq[-1][:4] != row): seq.append(row + (0,))
            if st == 0xf: seq[-1] = seq[-1][:4] + (seq[-1][4] + 1,)
            if seq and st != 0xf: break
            f.wait_frames(1)
        if seq: break
    print('  vent sequence (state, d73, d74, action, frames):', seq)
    check('he entered the vent (state 0x0f)', seq, button=button)
    walk_in = {r[3] for r in seq if r[1] == 0 and r[2] == 0}
    walk_out = {r[3] for r in seq if r[1] == 0 and r[2] == 1}
    check('walk in plays jumpdowntube, not the crawl', a_in in walk_in and 30 not in walk_in, acts=sorted(walk_in))
    check('walk out plays jumpoutoftube, not the crawl', a_out in walk_out and 30 not in walk_out, acts=sorted(walk_out))
    check('he comes out (state -1 again)', s8(boy + 0xd7d) == -1, state=s8(boy + 0xd7d))

    # young Boba's set-up (his "in" is his crawl, so bobIn has an extra_ action): his jump-in under extra_idle (124)
    cls = U(boy + 0x60)                                             # test assist: the file under 124, as the loader
    for t in (U(cls + 0xc), U(cls + 8)): f.write_u32(t + 4 * 124, U(t + 4 * a_in))   # fills both tables (0xe24ac)
    st = U(boy + 0x64); e = U(st + 0x10)
    while U(e) and C.cstr(f, U(e), 32).lower() != 'jumpdowntube': e += 68
    f.write(e + 4, struct.pack('<h', 124)); f.wait_frames(30)
    p3 = fl3(pts + 36)
    for _ in range(3):
        f.teleport(p3[0], p3[1] - 0.11, p3[2], hold=0.3); f.wait_frames(20)
        if s8(boy + 0xd7d) == -1: break
    f.press('circle'); seq2 = []
    for k in range(600):
        st_ = s8(boy + 0xd7d); row = (st_, f.read(boy + 0xd73, 1)[0], f.read(boy + 0xd74, 1)[0], s16(boy + 0x4e))
        if st_ == 0xf and (not seq2 or seq2[-1][:4] != row): seq2.append(row + (0,))
        if st_ == 0xf: seq2[-1] = seq2[-1][:4] + (seq2[-1][4] + 1,)
        if seq2 and st_ != 0xf: break
        f.wait_frames(1)
    print('  extra_ vent sequence:', seq2)
    check('jump-in under an extra_ action: plays, then on to the far end', {r[3] for r in seq2 if r[1] == 0 and r[2] == 0} == {124}
          and any(r[2] == 1 for r in seq2) and s8(boy + 0xd7d) == -1, state=s8(boy + 0xd7d))
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS %d of %d' % (sum(res), len(res)) if res and all(res) else 'FAIL %d of %d' % (sum(res), len(res)))
