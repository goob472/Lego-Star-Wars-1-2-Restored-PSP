"""Gadgets that wait for a trigger, a chain or a delay stay still when the area starts, as in LSW1 (#205). PASS/FAIL from memory.

LSW1's obstacle reset clears the play flag of every piece; the PSP's level start set it again, so these ran by themselves.
Per area: the pieces named in WAIT stand at frame 1 for 5 s (Vader_A: 2 s) with nobody near, their play
flag clear (a hidden chain step does not move, but would start by itself once shown); then START, what starts them:
- Kamino_C (colour steps), Factory_D (the pot), Grievous_A (bonus latch): their trigger pieces are done (the Force record
  behind the piece, its animation played, or Kamino_C's two floor tiles open); the gadget must then play its pieces. Kamino_C's second step then waits too.
- Vader_A: the eight plates (start_wait=13.8, auto_start) fall together once the delay is over. Player 1 is held in the air: dying starts
  the delays again.
- Jedi_B: mine_01 is set off; its last chain step (mine_01c, neither auto_start nor a trigger) must still play.
- Gunship_A: the waiting only.
usage: python check_gadget_wait.py kamino_c | factory_d | grievous_a | vader_a | jedi_b | gunship_a  [control]
  control: sets the play flag again while waiting, as the PSP's level start did before the fix: must FAIL
"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; G = lambda x: x + 0x08804000; res = []; ok = lambda p: 0x08800000 < p < 0x0c000000
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
# area -> (index of the obstacle in the area's list, what it is, moving pieces by place in it), all that must wait
WAIT = {'kamino_c': [(16, 'set1', (0, 5)), (17, 'set1done', (1, 3)), (18, 'set2done', (2, 4))],
        'factory_d': [(5, 'pot_fall1', (0,)), (4, 'pot_b', (0,))],
        'grievous_a': [(24, 'catch2', (0,)), (17, 'blast_3_b_col1', (9,))],
        'vader_a': [(14, 'wobble_10_1-8', tuple(range(8)))],
        'jedi_b': [(15, 'mine_01c', (0,))],
        'gunship_a': [(5, 'wall_b1', (0,)), (13, 'wall_b2', (0,))]}
START = {'kamino_c': 16, 'factory_d': 5, 'grievous_a': 24}       # started here through its trigger pieces


def check(name, good, **kw):
    res.append(bool(good)); print('%-62s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def pieces(i, tag=0x20):
    o = U(U(U(lt.CUR_AREA) + 0x250) + 4 * i); g = U(o + tag)
    return [U(U(g + 0x14) + 28 * q + 0xc) for q in range(f.read(g + 15, 1)[0])] if ok(g) else []


def finish(i):
    """the ,trigger pieces of obstacle i are done, as 0x1886c8 reads them; called every frame, the game takes it back. -> how many"""
    g = U(U(U(U(lt.CUR_AREA) + 0x250) + 4 * i) + 0x1c); n = f.read(g + 15, 1)[0]
    for q in range(n):
        e = U(g + 0x14) + 28 * q; rec = U(U(e + 0x18) + 0x28); a = U(e + 0xc)
        if ok(rec): f.write_u32(rec + 0x20, U(rec + 0x20) | 1)
        elif ok(a) and area != 'kamino_c': f.write_u32(a + 0x50, U(a + 0x50) | 1)
    if area == 'kamino_c':                              # floor tiles side1_dot1 and side2_dot3: doors that open for who stands on them
        for d in (10, 15): f.write(U(U(U(lt.CUR_AREA) + 0x250) + 4 * d) + 0x77, b'\x01')
    return n


def levers(i):
    """Grievous_A: the Force takes a done flag back each frame while the lever has not moved, so set it as 0x1886c8 starts reading"""
    o = U(U(U(lt.CUR_AREA) + 0x250) + 4 * i); ws = f.ws; ws.settimeout(15); at = G(0x1886c8)

    def rx(ev):
        while True:
            m = json.loads(ws.recv())
            if m.get('event') == ev: return m
    tx = lambda ev, **p: ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
    tx('cpu.breakpoint.add', address=at, enabled=True, condition='a0 == 0x%x' % o); rx('cpu.breakpoint.add'); rx('cpu.stepping')
    n = finish(i)
    tx('cpu.breakpoint.remove', address=at); rx('cpu.breakpoint.remove'); tx('cpu.resume'); f._last_tick = None
    return n


def hold():
    if area == 'vader_a': f.teleport(0.1, 1.5, 5.6, hold=0.02)


def frame(a): return round(struct.unpack('<f', f.read(a + 0x4c, 4))[0], 1) if ok(a) else 0


def frames(i, which): p = pieces(i); return [frame(p[q]) for q in which]


def state(i): return U(U(U(U(lt.CUR_AREA) + 0x250) + 4 * i) + 0x24)


area = sys.argv[1]; CONTROL = 'control' in sys.argv
try:
    f = C.start(); U = f.read_u32; key = 'l1vader_a' if area == 'vader_a' else area; aid = C.AREA[key]['id']
    f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if aid in l['areas'])); f.write_u32(lt.NEXT_LEVEL, aid)
    for k in range(2000):
        if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(2)
    N = 12 if area == 'vader_a' else 30                 # Vader_A: well inside its delay
    top = {i: 1 for i, n, w in WAIT[area]}; st = {i: 0 for i in top}
    flag = {i: 0 for i in top}
    for k in range(N):
        for i, n, w in WAIT[area]:
            for a in [pieces(i)[q] for q in w]:
                if CONTROL and frame(a) <= 1: f.write_u32(a + 0x50, U(a + 0x50) | 1)     # again after each restart, as it was
                flag[i] |= U(a + 0x50) & 1
        for i, n, w in WAIT[area]: top[i] = max(top[i], *frames(i, w)); st[i] = max(st[i], state(i))
        hold(); f.wait_frames(10)
    for i, n, w in WAIT[area]: check('%s %s waits' % (area, n), top[i] <= 1 and st[i] == 0 and not flag[i], frame=top[i], state=st[i], flag=flag[i])
    if area in START:
        i = START[area]; w = next(w for j, n, w in WAIT[area] if j == i); top = [1] * len(w); end = 0
        for k in range(300):
            if area == 'grievous_a':
                if k == 0: n = levers(i)
            elif end == 0: n = finish(i)
            top = [max(x) for x in zip(top, frames(i, w))]; end = max(end, state(i)); f.wait_frames(2)
            if end == 2 and k > 150: break
        # Kamino_C's animation is 7 frames long, over between two looks: the state (2 = past frame 1) and the next step show it
        check('... its %d triggers done, it plays' % n, n and end == 2 and (min(top) > 5 or area == 'kamino_c'), frames=top, state=end, now=state(i))
        if area == 'kamino_c':
            step = f.read(U(lt.CUR_AREA) + 0x1d0 + 9, 1)[0]; t = max(frames(17, (1, 3)))
            check('... and the second step (1, counted from 0) is up and waits', step == 1 and t <= 1 and state(17) == 0, step=step, frame=t, state=state(17))
    if area == 'grievous_a':                            # the rubble (#160): its trigger is the blown-up blast_2_blowup1
        levers(17); top = [1] * 10
        for k in range(100): top = [max(x) for x in zip(top, frames(17, range(10)))]; f.wait_frames(2)
        check('... blast_2_blowup1 done, the rubble falls', min(top) > 40, frames=top)
    if area == 'jedi_b':
        top = 1; n = 0
        for k in range(400):
            if n < 60 and state(13) == 0: f.write(U(U(U(lt.CUR_AREA) + 0x250) + 4 * 13) + 0x77, b'\x01'); n += 1
            top = max(top, frames(15, (0,))[0]); f.wait_frames(3)
            if top > 10: break
        check('... mine_01 set off, its last step plays', top > 10, frame=top, state=state(15))
    if area == 'vader_a':
        o = U(U(U(lt.CUR_AREA) + 0x250) + 4 * 14); left = lambda: struct.unpack('<f', f.read(o + 0x8c, 4))[0]
        early = 0; top = [1] * 8; low = 99
        for k in range(400):
            hold(); fr = frames(14, range(8)); low = min(low, left())       # the delay after the plates: the game runs on between reads
            if max(fr) > 1 and low > 0: early += 1
            top = [max(x) for x in zip(top, fr)]; f.wait_frames(6)
            if min(top) > 40: break
        check('... the eight plates fall together when the delay is over', not early and min(top) > 40, early=early, delay_left=round(low, 2), frames=top)
    print('RESULT:', 'PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res)))
finally:
    __import__('killmine').killmine()
sys.exit(0 if res and all(res) else 1)
