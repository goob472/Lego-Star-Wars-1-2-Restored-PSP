"""Issues #28, #159: the Force glow of a build group sits on the group's own pieces, as in LSW1, in every LSW1 area.

LSW2 places the glow (GAMEQ_force_glow 0x169180 -> 0x168c04) of a group whose parts carry flag 0x200 at the middle of
the box around its parts' bounding spheres (each sphere's radius x 0.75), counting every part with flag bit 0x1 or 0x8
(0x168e00 / 0x168f1c). LSW1 (0x282f54) counts only the parts its own data makes Force-able (static +0x34 & 9). Parts
LSW1 does not count (hidden terrain cubes, collision pieces, some loose bricks) used to get the build-pile template's
bit 0x1, so the glow sat between the pile and them: up to 1.6 below the hangar gates of Negotiations C
(LSW1-PSP/tools/forcefile.py, mixed_parts).

Each LSW1 area whose .for has such a group is loaded. The test reads the flags the game loaded, applies 0x168c04's
group rule, and checks every group: the parts it counts must be the parts LSW1 counts. It also reports how far the
glow is from the middle of LSW1's parts, with and without the parts LSW1 leaves out.
#159: LSW1 also leaves out parts with the .for record's fifth v3 byte ('aside'; PSP flag 0x800), and it goes to the middle of
the group only if a counted part has the v0x10 byte ('whole'; PSP flag 0x200); else the glow is on the piece aimed at.
PASS: in every area, every such group counts exactly LSW1's parts and has the whole-group flag exactly where LSW1 has it.
FIX=0 sets bit 0x1 again and clears 0x800 on the parts LSW1 leaves out (in memory, the old conversion): those groups then fail.
AREAS=201,199 limits the areas (ids); SKIP=270,... leaves out areas (none by default: Cruiser A's crash, #54, is gone);
SKIP_OK=244 (default): the only area where a group may have nothing to place (Kamino C empties its Force list after
loading); a skip anywhere else fails.
usage: python force_glow.py"""
import os, sys, glob, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools')); import forcefile
lt = C.lt
FIX = os.environ.get('FIX', '1') != '0'
WORLDP = 0x08804000 + 0x25c4a0                                     # GAMEL1FS_worldp: level object data (+0x808 Force groups)
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt'))
     if len(l.split()) == 2}

# LSW1's view: {area id: {LSW1 group: (names LSW1 counts, names it leaves out, glow at the middle of the group)}}
want = {}; ALL = os.environ.get('ALL') == '1'                        # ALL=1: also the groups LSW1 counts whole
by_name = {v['lsw1_name'].lower(): v['id'] for v in C.AREA.values() if v.get('lsw1_name')}
for p in sorted(glob.glob(os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', '*.for'), recursive=True)):
    if os.sep + 'jim' + os.sep in p: continue
    aid = by_name.get(os.path.basename(p)[:-4].lower())
    if aid is None: continue
    g = {}
    for e in forcefile.read_lsw1(open(p, 'rb').read()):
        if e['type'] == 8: g.setdefault(e['group'], []).append(e)
    for k, es in g.items():
        nm = lambda e: e['name'][:19].decode('latin-1').lower()
        inn = {nm(e) for e in es if (e['hit'][0] or e['hit'][3]) and not e['aside']}
        out = {nm(e) for e in es if not any(e['hit']) or e['aside']}
        whole = any(e['whole'] for e in es if nm(e) in inn)
        if inn and (out or ALL): want.setdefault(aid, {})[k] = (inn, out, whole)
if os.environ.get('AREAS'): want = {a: v for a, v in want.items() if a in {int(x) for x in os.environ['AREAS'].split(',')}}
SKIP = {int(x) for x in os.environ.get('SKIP', '').split(',') if x}
want = {a: v for a, v in want.items() if a not in SKIP}
SKIP_OK = {int(x) for x in os.environ.get('SKIP_OK', '244').split(',') if x}   # 244 Kamino C empties its Force list right after loading
print('areas with groups LSW1 counts only in part:', len(want), 'groups:', sum(len(v) for v in want.values()), flush=True)

f = C.start(); U = f.read_u32
FL = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n))
OK = lambda p: 0x08800000 <= p < 0x0c000000
NAME = lambda p: C.cstr(f, p, 20).lower() if OK(p) else ''


def goto(A):
    f.write_u32(S['from_diner'], next(l['id'] for l in C.man['levels'] if A in l['areas'])); f.write_u32(lt.NEXT_LEVEL, A)
    for k in range(900):
        if lt.area(f) == A: break
        f.wait_frames(5)
    for k in range(400):                                       # the Force set-up runs after the opening crawl (+0x848)
        a = U(lt.CUR_AREA)
        if a and U(a + 0x848): return True
        if U(0x08804000 + 0x25c49c) == 1 and k % 10 == 0: f.press('start')
        f.wait_frames(5)
    return False


def sphere(rec):
    """0x16368 / 0x16420: an animated special (h[1]) takes its model's sphere (+0x34 centre, +0x40 radius) and its instance's
    matrix; a scene special (h[2]) its own (+0xa0, +0xac) and matrix (+0x40, or the one +0xc4 points to). Centre through the
    matrix, radius x 0.75 (0x168e4c)."""
    h0, h1, h2 = U(rec + 0xc), U(rec + 0x10), U(rec + 0x14)
    if h1:
        inst = U(h1 + 0x40); m = FL(U(inst + 0x48) or inst, 16)
        mdl = U(U(h0 + 0x14) + 4 * struct.unpack('<h', f.read(inst + 0x40, 2))[0]); c = FL(mdl + 0x34, 3); r = FL(mdl + 0x40)[0]
    else:
        v = U(h2 + 0xc4); m = FL(h2 + 0x40 if v in (0, 0xffffffff) else v, 16); c = FL(h2 + 0xa0, 3); r = FL(h2 + 0xac)[0]
    return [c[0] * m[0] + c[1] * m[4] + c[2] * m[8] + m[12], c[0] * m[1] + c[1] * m[5] + c[2] * m[9] + m[13],
            c[0] * m[2] + c[1] * m[6] + c[2] * m[10] + m[14]], r * 0.75


def mid(parts):
    lo = [min(w[k] - r for w, r in parts) for k in range(3)]; hi = [max(w[k] + r for w, r in parts) for k in range(3)]
    return [(a + b) / 2 for a, b in zip(lo, hi)]


res = []; cleared = 0; skipped = 0
try:
    for A in sorted(want):
        if not goto(A): print(A, 'Force set-up not reached', flush=True); res.append(False); continue
        t0 = U(U(WORLDP) + 0x808); a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
        grp_of = {}                                                # loaded Force records of a build group: name -> group
        for i in range(min(bn, 1024)):
            r = bp + 200 * i; ty = U(r + 0x40); nm = NAME(U(r + 8))
            if nm and OK(ty) and U(ty + 4) == 1: grp_of[nm] = struct.unpack('<h', f.read(ty + 0xa, 2))[0]
        for lg, (inn, out, whole) in sorted(want[A].items()):
            g = lg + 8; t = t0 + g * 0x350; n = U(t + 0x340); counted = set(); allp = {}; flag = 0; nospecial = []   # forcefile: group + 8
            parts = [U(t + 4 * i) for i in range(n)] if 0 < n <= 208 else []
            if not parts or not all(OK(pr) and OK(U(pr + 0x40)) for pr in parts):
                live = sorted(k for k in inn | out if grp_of.get(k) == g)
                if live:                                           # parts of it are loaded, but the table cannot place them
                    print('%3d g%-3d table entry unreadable (n %d) with loaded parts %s' % (A, g, n, live[:4]), flush=True); res.append(False)
                else:                                              # none of its parts loaded as a build group: 0x168c04 never reads it
                    print('%3d g%-3d not a build group in this area (no loaded part; table n %d): nothing to place' % (A, g, n), flush=True)
                    skipped += 1; res.append(A in SKIP_OK)        # expected only where the area is known to do this
                continue
            for pr in parts:
                ty = U(pr + 0x40); nm = NAME(U(pr + 8))
                fl = struct.unpack('<H', f.read(ty + 0xc, 2))[0]
                if not FIX and nm in out and (not fl & 1 or fl & 0x800):
                    fl = (fl | 1) & ~0x800; f.write(ty + 0xc, struct.pack('<H', fl)); cleared += 1
                if not (U(pr + 0x10) or U(pr + 0x14)): nospecial.append(nm); continue
                allp[nm] = sphere(pr)
                if (fl & 9) and not fl & 0x800: counted.add(nm); flag |= fl & 0x200
            got_in = inn & set(allp)
            if not got_in and not counted:                         # its Force parts are done (out of the table): nothing to place
                print('%3d g%-3d none of its Force parts in the game\'s group table now: nothing to place' % (A, g), flush=True)
                skipped += 1; res.append(A in SKIP_OK); continue
            ok = bool(got_in) and counted == got_in and bool(flag) == whole and not nospecial
            if nospecial: print('   parts with no special:', nospecial[:6], flush=True)
            d = lambda names: max(abs(x - y) for x, y in zip(mid([allp[k] for k in names]), mid([allp[k] for k in got_in]))) if names and got_in else -1
            off = d(counted)
            res.append(ok)
            print('%3d g%-3d %2d parts: counted %2d, LSW1 counts %2d, left out %2d, glow on %s (LSW1 %s)  counting every part puts the middle %.2f off %s' % (
                A, g, n, len(counted), len(got_in), len(out & set(allp)), *('the group' if x else 'the piece' for x in (flag, whole)), d(set(allp)), 'ok' if ok else 'WRONG (now %.2f off)' % off), flush=True)
finally:
    __import__('killmine').killmine()
if not FIX: print('FIX=0: bit 0x1 set again on', cleared, 'parts', flush=True)
print('RESULT: %s (%d of %d groups right; %d not build groups in their area)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res), skipped), flush=True)
