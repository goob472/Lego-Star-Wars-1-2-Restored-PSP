"""Issue #182: Yoda's sabre-out spins, and LSW1 animations the LSW2 .txt files did not declare. PASS/FAIL from memory and
the built pspdat.dat.

1. The data (LSW_DAT, the build's pspdat.dat): the LSW2 .txt files carry the added blocks (battle droid powereddownidle and
   sit, Obi-Wan tiedup and captive, Grievous takehit, Kaminoan dance), each with an action, and every pack that reads them
   has the file (lsw1_chars_install.class_anims, anim_actions.add); the stormtrooper's walkbackwards, the Rebel
   trooper's forcepushed and Leia's idle2 are there, retargeted to the LSW2 skeleton's bone count.
2. Kashyyyk_A, Yoda with the sabre out: moving he hops with spin / spin2 / spin3 (PSP actions run 3, run2 0x17, run3 0x1d;
   +0xd6f 1..3, LSW1 0x279164), never LSW2's tiptoe2 (0x41); jump pressed standing is a plain jump (6), no backflip (0xc);
   jump twice plays jump2 (9).
3. Sabre away: moving is tiptoe (4) with no spin.
4. Negotiations_A: a powered-down battle droid (deactivated.scp, OverrideAnimation "from=idle" "to=powereddownidle")
   plays the action its block has (it kept its idle before).
  LSW_DAT=<out>/PSP_GAME/USRDIR/pspdat.dat [LT_SYMBOLS=<work>/.../blob_symbols.txt] tools/venv-mac/bin/python \
      work/lsw1_levels/build/test/check_yoda_182.py
"""
import os, sys, re, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools'))
import fpk
from ttdat import TTDat
SYM = os.environ.get('LT_SYMBOLS') or os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(SYM) if len(l.split()) == 2}
lt.fast.SYMBOLS = SYM                     # the game select screen (lt.pick_lsw2) reads its state from these
G = lambda x: x + 0x08804000
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-60s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


# 1. the data
dat = TTDat(os.environ.get('LSW_DAT', os.path.expanduser('~/dev/lsw-out/LSW1-2-Restored/PSP_GAME/USRDIR/pspdat.dat')))
low = {n.lower(): n for n in dat.names.values()}


def block_action(txt, anim):
    m = re.search(r'(?is)anim_start\s*=\s*"%s"\s*[\r\n]+\s*action\s*=\s*"([^"]+)"' % re.escape(anim), txt)
    return m.group(1) if m else None


def pack_has(arc, anim):
    return arc in low and any(f['name'].split('\\')[-1].lower() == anim + '.an3' for f in fpk.read(dat.read(low[arc]))['files'])


for folder, txt, anims, packs in (('battledroid', 'battledroid', ('powereddownidle', 'sit'), ('battledroid', 'battledroid_commander', 'l1battledroid')),
                                  ('obiwankenobi', 'obiwankenobi', ('tiedup', 'captive'), ('obiwankenobi', 'obiwankenobi_ep3', 'l1obiwankenobi')),
                                  ('grievous', 'grievous', ('takehit',), ()), ('kaminoan', 'kamino', ('dance',), ())):
    t = dat.read(low['chars/%s/%s.txt' % (folder, txt)]).decode('latin-1')
    acts = {a: block_action(t, a) for a in anims}
    check('1. %s.txt declares %s' % (txt, '/'.join(anims)), all(acts.values()), acts=acts)
    miss = [(p, a) for p in packs for a in anims if not pack_has('chars/%s/%s.fpk' % (folder, p), a)]
    check('1. %s packs hold them' % folder, not miss, missing=miss)
# retargeted onto the LSW2 skeleton (LSW1-PSP/tools/ani_retarget.py): the pack's file has the LSW2 bone count
for folder, anim, act, nb in (('stormtrooper', 'walkbackwards', 'walkbackwards', 25), ('rebelscum', 'forcepushed', 'pushed', 26),
                              ('princessleia', 'idle2', 'idle2', 28)):
    a = block_action(dat.read(low['chars/%s/%s.txt' % (folder, folder)]).decode('latin-1'), anim)
    arc = 'chars/%s/%s.fpk' % (folder, folder)
    ent = [e for e in fpk.read(dat.read(low[arc]))['files'] if e['name'].split('\\')[-1].lower() == anim + '.an3'] if arc in low else []
    bones = struct.unpack_from('<H', ent[0]['data'], 0x10)[0] if ent else None
    check('1. %s %s -> %s, %s bones' % (folder, anim, act, nb), a == act and bones == nb, action=a, bones=bones)
# young Anakin's / young Boba's vent jumps (lsw1_moves.c lsw1_vent_in / _out look them up by name)
for folder, pairs in (('anakin_boy', (('jumpdowntube', 'in'), ('jumpoutoftube', 'out'))),
                      ('bobafett_boy', (('bobin', 'extra_'), ('bobout', 'out')))):
    t = dat.read(low['chars/%s/%s.txt' % (folder, folder)]).decode('latin-1')
    got = {a: block_action(t, a) for a, _ in pairs}
    check('1. %s vent jumps declared' % folder, all((got[a] or '').lower().startswith(w) for a, w in pairs), acts=got)
droid_act = block_action(dat.read(low['chars/battledroid/battledroid.txt']).decode('latin-1'), 'powereddownidle')

try:
    f = C.start(); U = f.read_u32
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    names = []
    for k in range(142):
        names.append(C.cstr(f, U(G(0x253f34) + 4 * k), 32).lower())

    def go(area):
        lv = next(l for l in C.man['levels'] if area in l['areas']); hub = U(G(0x2498dc))
        for k in range(900):
            f.write_u32(G(S['from_diner']), lv['id'])            # the Diner clears it: write it until the level runs
            if k % 120 == 0: f.write_u32(lt.NEXT_LEVEL, area)
            if lt.area(f) == area: break
            f.wait_frames(5)
        for k in range(200):
            p = U(G(0x2498dc))
            if 0x08800000 < p != hub: break
            f.wait_frames(30)
        f.wait_frames(240)
        return U(G(0x2498dc))

    p1 = go(282)
    check('Kashyyyk_A: player 1 is Yoda', s16(p1 + 0xf64) == 5, id=s16(p1 + 0xf64))
    pos = lambda: struct.unpack('<3f', f.read(p1 + 0x6c, 12))
    for k in range(40):
        a0 = pos(); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20)
        if abs(pos()[0] - a0[0]) + abs(pos()[2] - a0[2]) > 0.01: break
    check('the player has control', k < 39, waited=k)

    def watch(n):
        acts, spin = set(), set()
        for _ in range(n):
            acts.add(s16(p1 + 0x4e)); spin.add(f.read(p1 + 0xd6f, 1)[0]); f.wait_frames(1)
        return acts, spin
    f.stick(1, 0); a, sp = watch(120); f.stick(0, 0); f.wait_frames(60)
    check('3. sabre away, moving: tiptoe, no spin', 4 in a and not ({3, 0x17, 0x1d} & a) and sp == {0}, acts=sorted(a), spin=sorted(sp))
    f.press('square'); f.wait_frames(60)
    check('the sabre is out', U(p1 + 0xc64) != 0, c64=hex(U(p1 + 0xc64)))
    f.stick(1, 0); a, sp = watch(150); f.stick(0, 0); f.wait_frames(90)
    check('2. sabre out, moving: hops with two spins at least', len({3, 0x17, 0x1d} & a) >= 2 and sp - {0} <= {1, 2, 3},
          acts=sorted(a), spin=sorted(sp))
    check('2. ... and never tiptoe2 (0x41)', 0x41 not in a, acts=sorted(a))
    for _ in range(40):                                          # standing on the ground (state -1)
        if struct.unpack('<b', f.read(p1 + 0xd7d, 1))[0] == -1: break
        f.wait_frames(5)
    f.press('cross'); a, sp = watch(70); f.wait_frames(40)
    check('2. jump pressed standing: jump, no backflip, no spin', 6 in a and 0xc not in a and sp == {0}, acts=sorted(a), spin=sorted(sp))
    f.press('cross'); f.wait_frames(8); f.press('cross'); a, sp = watch(80); f.wait_frames(40)
    check('2. jump twice: jump2', 9 in a and 0xc not in a, acts=sorted(a))

    go(next(a['id'] for a in C.man['areas'] if a['name'].lower() == 'negotiations_a'))
    base, n = U(G(0x25c558)), U(G(0x25de9c)); seen = {}
    want = names.index(droid_act.lower()) if droid_act else -1
    for k in range(20):
        for i in range(min(n, 64)):
            c = base + i * 0xf68
            seen[i] = s16(c + 0x4e)
        if want in seen.values(): break
        f.wait_frames(30)
    check('4. Negotiations_A: a powered-down droid plays %s (%d)' % (droid_act, want), want in seen.values(),
          acts=sorted(set(seen.values())))
    print('PASS' if all(res) else 'FAIL', '%d of %d' % (sum(res), len(res)))
finally:
    __import__('killmine').killmine()
