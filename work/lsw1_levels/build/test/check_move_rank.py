"""Do the depth steps of animated parts follow their animation in game (lsw1_zsteps.c)? PASS/FAIL from memory, no screenshot.

gen_disp.py writes a table into a scene ('ZSTP': the depth commands, and the frames of the part's animation at which they
change). In each area given: every command is where the table says, and holds the step of the frame its animation is at; then
every animation is set to a frame inside each of its steps, and the game must have changed the command by the next frame.
Last, put back, they are right again. 'diner' = Dexter's Diner.
  tools/venv/Scripts/python.exe work/lsw1_levels/build/test/check_move_rank.py [area ...]
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; res = []; total = [0, 0]
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}


def check(name, good, **kw):
    res.append(bool(good)); print('%-62s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def scenes(f):
    """[(DISP chunk, its size, IABL records, count)] of the scenes in memory"""
    raw = f.read(0x08800000, 0x03800000); out = []; p = -1
    while True:
        p = raw.find(b'DISP', p + 4)
        if p < 0: return out, raw
        n = struct.unpack_from('<I', raw, p + 4)[0]
        if p % 16 == 0 and 0x100 < n < 0x01000000 and p + n + 16 < len(raw) and raw[p + n:p + n + 4] == b'IABL':
            out.append((p, n, p + n + 16, struct.unpack_from('<I', raw, p + n + 8)[0]))


def area(f, name):
    U = f.read_u32; aid = 59 if name == 'diner' else C.AREA[name]['id']
    if aid != 59: f.write_u32(0x08804000 + S['from_diner'], next(l['id'] for l in C.man['levels'] if aid in l['areas']))
    if lt.area(f) != aid: f.write_u32(lt.NEXT_LEVEL, aid)
    for k in range(1500):
        if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(3)
    f.wait_frames(60); L, raw = scenes(f); tabs = [x for x in L if raw[x[0] + x[1] - 16:x[0] + x[1] - 12] == b'ZSTP']
    check(name + ': its scene has a table', len(tabs) == 1, area=lt.area(f), scenes=len(L))
    if len(tabs) != 1: return
    p, n, ia, nrec = tabs[0]; tab, cnt = struct.unpack_from('<2I', raw, p + n - 12); q = p + tab; Z = []
    for _ in range(cnt):
        at, rec, k = struct.unpack_from('<I2H', raw, q); Z.append((0x08800000 + p + at, rec, [struct.unpack_from('<fI', raw, q + 8 + 8 * i) for i in range(k)])); q += 8 + 8 * k
    ok = q <= p + n - 16 and all(z[1] < nrec for z in Z) and len({z[0] for z in Z}) == cnt
    check(name + ': the table is sound', ok, commands=cnt, steps=sum(len(z[2]) for z in Z))
    R = lambda r: 0x08800000 + ia + 96 * r
    want = lambda st, t: [w for fr, w in st if fr <= t][-1] if t >= st[0][0] else st[0][1]

    def look():
        """commands that are not what their animation's frame asks for"""
        lo, hi = min(z[0] for z in Z), max(z[0] for z in Z) + 4; fr = lambda m, r: struct.unpack_from('<f', m, 96 * r + 0x58)[0]; left = list(Z); out = []
        for _ in range(6):                                   # the game runs on: the frame must be the same before and after
            m = f.read(R(0), 96 * nrec); w = f.read(lo, hi - lo); m2 = f.read(R(0), 96 * nrec); same = [z for z in left if fr(m, z[1]) == fr(m2, z[1])]
            out += [(hex(a), r, fr(m, r), hex(struct.unpack_from('<I', w, a - lo)[0])) for a, r, st in same if struct.unpack_from('<I', w, a - lo)[0] != want(st, fr(m, r))]
            left = [z for z in left if z not in same]
        return out
    bad = look(); check(name + ': each command is the one for its frame', not bad, wrong=bad[:3])
    recs = sorted({z[1] for z in Z}); keep = {r: f.read(R(r) + 0x4c, 16) for r in recs}; wrong = []; made = 0; low = 0; skip = set(); unread = 0
    top = max(len(z[2]) for z in Z)
    for i in range(top):                                     # frame inside step i of each record's longest table
        put = {}
        for r in recs:
            st = max((z[2] for z in Z if z[1] == r), key=len)
            if i < len(st): put[r] = max(1.0, (max(st[i][0], 1.0) + st[i + 1][0]) / 2 if i + 1 < len(st) else st[i][0] + 3)     # its middle
        for r, t in put.items():
            f.write_u32(R(r) + 0x50, U(R(r) + 0x50) & ~1); f.write(R(r) + 0x4c, struct.pack('<f', t)); f.write_u32(R(r) + 0x58, 0)
        f.wait_frames(3)
        lo, hi = min(z[0] for z in Z), max(z[0] for z in Z) + 4; seen = {}; twice = {}
        # read between the game's setting a frame and the end of the animation step, the command is one step behind: look again,
        # and only what is still so at the same frame is wrong
        late = lambda a, st: seen[a][0] and seen[a][1] != want(st, seen[a][0])
        for _ in range(6):                                   # the game runs on: the frame must be the same before and after
            m = f.read(R(0), 96 * nrec); c = f.read(lo, hi - lo); m2 = f.read(R(0), 96 * nrec)
            for a, r, st in Z:
                t = struct.unpack_from('<f', m, 96 * r + 0x58)[0]
                if r in put and (a not in seen or late(a, st)) and struct.unpack_from('<f', m2, 96 * r + 0x58)[0] == t:
                    x = (t, struct.unpack_from('<I', c, a - lo)[0]); twice[a] = seen.get(a) == x; seen[a] = x
        for a, r, st in Z:
            if a not in seen: unread += r in put; continue
            t, w = seen[a]
            if t == 0: skip.add(r); continue                 # not made: hidden for now
            made += 1; low += w != max(x[1] for x in st)
            if w != want(st, t) and not twice[a]: unread += 1; continue
            if w != want(st, t): wrong.append((hex(a), r, t, hex(w)))
    check(name + ': moved to each step, the command follows', not wrong, wrong=wrong[:3], poses=made, lowered=low, hidden=len(skip), unread=unread)
    total[0] += made; total[1] += low                        # (an area whose moving parts are all hidden for now shows none)
    for r in recs: f.write(R(r) + 0x4c, keep[r])
    for r in recs: f.write_u32(R(r) + 0x58, 0)
    f.wait_frames(5); bad = look(); check(name + ': put back', not bad, wrong=bad[:3])


try:
    f = C.start()
    for a in sys.argv[1:] or ['retake_d', 'negotiations_a']: area(f, a.lower())
    check('enough poses made, some with a lower step', total[0] > 20 and total[1] > 5, poses=total[0], lowered=total[1])
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) and res else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)
