"""Do the depth lifts arrive in the game (lifts.py, lsw1_zsteps.c; issues #89, #115, #150, #212)? PASS/FAIL from memory and GE dumps, no screenshot.

What the lifts are worth is check_lifts_212.py's business (no emulator); here: does the game draw with them? In each area given
- a frame's draws hold no other viewport Z scale and centre (GE 0x44, 0x47) than those of a lift (0 to 7, floor reflections -2), and some have one;
- the near clip is the one the lifts were made for;
- gen_disp.py's table in the scene ('ZSTP': where the two commands of a part are, and the lift from which frame of its animation on) is
  sound, and both commands are those of the frame its animation is at. Then every animation is set to a frame inside each of its steps: the
  game must have changed both by the next frame. Last, put back, they are right again.
'diner' = Dexter's Diner.
  python work/lsw1_levels/build/test/check_lifts_game_212.py [area ...]
"""
import base64, os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, *['..'] * 4))
sys.path[:0] = [HERE, os.path.join(HERE, '..', '..', 'tools'), os.path.join(ROOT, 'LSW1-PSP', 'tools')]
import check_level_end as C, emit, ge_dump, lifts, lsw1_install
lt = C.lt; res = []; total = [0, 0]
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
WORDS = {n: tuple(op << 24 | emit.f24(v) for op, v in zip((0x44, 0x47), lifts.command(n))) for n in range(-2, 8)}      # below 0: floor reflections (gen_disp.REFL_LIFT)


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


def drawn(f, name):
    """the depth settings of one frame's draws"""
    n = {w: k for k, w in WORDS.items()}
    for _ in range(12):                                      # an area can begin with a view that has little of it in the picture (Grievous_A)
        got = {}
        for R in ge_dump.prims(base64.b64decode(f.call('gpu.record.dump')['uri'].split(',', 1)[1])):
            k = 0x44 << 24 | R[0x44], 0x47 << 24 | R[0x47]; got[k] = got.get(k, 0) + 1
        if any(k not in n or n[k] > 0 for k in got): break
        f.wait_frames(60)
    odd = {(hex(a), hex(b)): c for (a, b), c in got.items() if (a, b) not in n}
    check(name + ': only depth settings of a lift', not odd and any(n[k] > 0 for k in got if k in n), draws={n[k]: c for k, c in sorted(got.items()) if k in n}, odd=list(odd.items())[:4])


def area(f, name):
    U = f.read_u32; aid = 59 if name == 'diner' else C.AREA[name]['id']
    if aid != 59: f.write_u32(0x08804000 + S['from_diner'], next(l['id'] for l in C.man['levels'] if aid in l['areas']))
    if lt.area(f) != aid: f.write_u32(lt.NEXT_LEVEL, aid)
    for k in range(1500):
        if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(3)
    f.wait_frames(60); near = struct.unpack('<f', f.read(U(0x08804000 + 0x25e258) + 0x34, 4))[0]; want_near = lsw1_install.PSP_NEARCLIP.get(name, 0.1)
    check(name + ': near clip', abs(near - want_near) < 1e-4, near=round(near, 4)); drawn(f, name)
    L, raw = scenes(f); tabs = [x for x in L if raw[x[0] + x[1] - 16:x[0] + x[1] - 12] == b'ZSTP']
    if not tabs: print(name + ': nothing changes its lift here', flush=True); return
    p, n, ia, nrec = tabs[0]; tab, cnt = struct.unpack_from('<2I', raw, p + n - 12); q = p + tab; Z = []
    for _ in range(cnt):
        at, rec, k = struct.unpack_from('<I2H', raw, q); Z.append((0x08800000 + p + at, rec, [struct.unpack_from('<fi', raw, q + 8 + 8 * i) for i in range(k)])); q += 8 + 8 * k
    ok = len(tabs) == 1 and q <= p + n - 16 and all(z[1] < nrec and all(s in WORDS for _t, s in z[2]) for z in Z) and len({z[0] for z in Z}) == cnt
    check(name + ': the table is sound', ok, places=cnt, steps=sum(len(z[2]) for z in Z))
    if not ok: return
    R = lambda r: 0x08800000 + ia + 96 * r; lo, hi = min(z[0] for z in Z), max(z[0] for z in Z) + 16
    want = lambda st, t: WORDS[[s for fr, s in st if fr <= t][-1] if t >= st[0][0] else st[0][1]]
    has = lambda m, a: (struct.unpack_from('<I', m, a - lo)[0], struct.unpack_from('<I', m, a - lo + 4)[0]); frame = lambda m, r: struct.unpack_from('<f', m, 96 * r + 0x58)[0]

    def look():
        """places that do not hold what their animation's frame asks for"""
        left = list(Z); out = []
        for _ in range(6):                                   # the game runs on: the frame must be the same before and after
            m = f.read(R(0), 96 * nrec); w = f.read(lo, hi - lo); m2 = f.read(R(0), 96 * nrec); same = [z for z in left if frame(m, z[1]) == frame(m2, z[1])]
            out += [(hex(a), r, frame(m, r), [hex(x) for x in has(w, a)]) for a, r, st in same if has(w, a) != want(st, frame(m, r))]
            left = [z for z in left if z not in same]
        return out
    bad = look(); check(name + ': each place has the lift of its frame', not bad, wrong=bad[:3])
    recs = sorted({z[1] for z in Z}); keep = {r: f.read(R(r) + 0x4c, 16) for r in recs}; wrong = []; made = changed = unread = 0; skip = set()
    for i in range(max(len(z[2]) for z in Z)):               # a frame inside step i of each record's longest table
        put = {}
        for r in recs:
            st = max((z[2] for z in Z if z[1] == r), key=len)
            if i < len(st): put[r] = max(1.0, (max(st[i][0], 1.0) + st[i + 1][0]) / 2 if i + 1 < len(st) else st[i][0] + 3)     # its middle
        for r, t in put.items():
            f.write_u32(R(r) + 0x50, U(R(r) + 0x50) & ~1); f.write(R(r) + 0x4c, struct.pack('<f', t)); f.write_u32(R(r) + 0x58, 0)
        f.wait_frames(3); seen = {}; twice = {}
        # read between the game's setting a frame and the end of the animation step, the commands are one step behind: look again,
        # and only what is still so at the same frame is wrong
        late = lambda a, st: seen[a][0] and seen[a][1] != want(st, seen[a][0])
        for _ in range(6):
            m = f.read(R(0), 96 * nrec); c = f.read(lo, hi - lo); m2 = f.read(R(0), 96 * nrec)
            for a, r, st in Z:
                t = frame(m, r)
                if r in put and (a not in seen or late(a, st)) and frame(m2, r) == t: x = (t, has(c, a)); twice[a] = seen.get(a) == x; seen[a] = x
        for a, r, st in Z:
            if a not in seen: unread += r in put; continue
            t, w = seen[a]
            if t == 0: skip.add(r); continue                 # not made: hidden for now
            made += 1; changed += w != want(st, 0.0)
            if w != want(st, t): unread += not twice[a]; wrong += [(hex(a), r, t, [hex(x) for x in w])] if twice[a] else []
    check(name + ': moved to each step, both commands follow', not wrong, wrong=wrong[:3], poses=made, changed=changed, hidden=len(skip), unread=unread)
    total[0] += made; total[1] += changed                    # (an area whose moving parts are all hidden for now shows none)
    for r in recs: f.write(R(r) + 0x4c, keep[r])
    for r in recs: f.write_u32(R(r) + 0x58, 0)
    f.wait_frames(5); bad = look(); check(name + ': put back', not bad, wrong=bad[:3])


try:
    f = C.start()
    for a in sys.argv[1:] or ['retake_d', 'negotiations_a', 'grievous_a']: area(f, a.lower())
    check('enough poses made, some with another lift', total[0] > 20 and total[1] > 5, poses=total[0], changed=total[1])
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) and res else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)
