"""Issue #116: allies walk onto LSW1's door pads by themselves, as in LSW1 (GoToDoorTrigger 0x2be4a0). PASS/FAIL from memory.

One area per run. What LSW1's scripts want before the allies go to the pads is set up first (SETUP); the party starts near the
pads, player 1 stands on one of them.
1. in the frame the door's trigger fires, an ally is on every other pad (the port's own record, l1dt_fired); in Free Play on as many
   as the trigger's freeplay_count asks for (2 at Retake_B's and Retake_E's six pads: player 1 and one ally);
2. nobody is placed: within 1.0 of the pads no ally moves further between two samples than it can run (0.15 + 3 a game second,
   at most 0.4 in a sample over 0.12 s), from the moment the party is set down; placing moved it up to 0.55 at once;
3. the door opens;
4. player 1, put on his pad once and before the allies come, is not pushed off it until 3 seconds after the door has opened;
5. a pad on the ally's own or a neighbouring path is found on the first call: the search begins where the ally is (LSW1 0x2be6a4).
usage: python check_doors_116.py AREA [freeplay] [short] [mark] [rate] [zero] [secs=N] [p1=PAD]
  freeplay: the same in Free Play, where the allies run the level's freeplay.scp
  mark (control): l1dt_mark = 1, the pad looked up on every call with the PSP's locator, which marks the node at the pad as held:
  Kashyyyk_D with p1=mini_pad_1 fails (the ally waits for the node in front of mini_pad_2 to be free).
  short (control): l1dt_short = 1, goal range 0.2, the port before #116 without its placing. Fails where the pads reach only 0.1
  (Retake_B, Retake_E); a pad that reaches 0.2 can still be pressed from its edge.
  rate (control): l1ar_rate_off = 1, characters off screen are moved in full every tenth frame, as the PSP does: in Kashyyyk_A
  the Wookiee from the cage beyond the gap mostly rides to and fro on the zip line for ever and the door stays shut.
  zero (control): l1dt_zero = 1, the search begins at the start of the graph: check 5 fails in Negotiations_C, where an
  ally's pad always lies on its own or a neighbouring path.
An ally that jumps more than 3 away in the first seconds, on a script started before, is put back at the pads (printed).
setup words: clear = enemies taken out, mid = start in the middle of the pads, at=X,Y,Z = start there, open=DOOR,... = doors open first,
force=OBJECT [stand=X,Y,Z] = player 1 builds it with the Force first, crew=TYPE = these characters go to the pads too,
p1=PAD = player 1's pad (else the one furthest from the allies)"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
AREAS = {'negotiations_a': 'mini_door1', 'negotiations_c': 'gate_door', 'negotiations_c2': 'mini_door', 'retake_b': 'pad_door_1',
         'retake_e': 'palace_window_1', 'l1maul_d': 'far_path', 'kashyyyk_a': 'pad_gate', 'kashyyyk_d': 'pad_gate'}
SETUP = {'negotiations_a': 'clear mid', 'negotiations_c': 'clear', 'negotiations_c2': 'clear open=pod_door1n,pod_door2n',
         'retake_b': 'clear at=-2.88,0.02,3.06', 'retake_e': 'clear at=-22.2,6.45,-55.3 force=flap1 stand=-20.31,6.45,-47.2', 'l1maul_d': 'clear mid open=pad1',
         'kashyyyk_a': 'clear crew=67 secs=90', 'kashyyyk_d': 'clear force=form_lift_a1 at=-29.75,1.9,-38.09'}
name = sys.argv[1]; opt = SETUP[name].split() + sys.argv[2:]; SHORT = 'short' in opt; MARK = 'mark' in opt; RATE = 'rate' in opt; ZERO = 'zero' in opt
NEAR = name == 'negotiations_c'                          # here an ally's pad lies on its own or a neighbouring path
secs = next((int(a[5:]) for a in reversed(opt) if a.startswith('secs=')), 20)
area = name.rstrip('2') if name.endswith('c2') else name
door = AREAS[name]
root = os.path.join(HERE, '..', 'lsw1', '_scan', 'levels', 'lsw1')
txt = next(os.path.join(d, x) for d, _, fs in os.walk(root) for x in fs if x == area + '.txt' and os.path.basename(d) == area)
cur = []; pads = []
for l in open(txt, errors='replace'):
    l = l.strip()
    if l == 'doortrigger_start': cur = []; count = 0
    elif l.startswith('freeplay_count='): count = int(l.split('=')[1])
    elif l == 'doortrigger_end':
        if 'door="%s"' % door in cur: pads = [x.split('"')[1].lower() for x in cur if x.startswith('trigger')]; NEED = min(count or len(pads), len(pads)) if 'freeplay' in opt else len(pads)
    else: cur.append(l)
f = C.start(); U = f.read_u32
V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))
rd = lambda v: [round(x, 2) for x in v]
f.write_u32(f.sym('l1dt_short'), int(SHORT)); f.write_u32(f.sym('l1dt_mark'), int(MARK)); f.write_u32(f.sym('l1ar_rate_off'), int(RATE)); f.write_u32(f.sym('l1dt_zero'), int(ZERO))
aid = C.AREA[area]['id']
if 'freeplay' in opt:                                    # a new save has no Free Play party (the loader needs one): the level's own, from its story
    lv = next(l for l in C.man['levels'] if aid in l['areas']); other = next(x for x in lv['areas'] if x not in (aid, C.AREA['kashyyyk_b']['id']))   # not Kashyyyk_B: Kashyyyk_A's caged Wookiees are gone after it
    f.write_u32(lt.NEXT_LEVEL, other); lt.wait_area(f, other, 150, presses_max=0); f.wait_frames(300); f.write_u32(C.FREEPLAY, 1)
f.write_u32(lt.NEXT_LEVEL, aid)
print(name, 'reached', lt.wait_area(f, aid, 150, presses_max=0), 'short', SHORT, 'freeplay', U(C.FREEPLAY), flush=True); f.wait_frames(120)
a = U(lt.CUR_AREA); arr = U(a + 0x250)
gz = {C.cstr(f, g, 32).lower(): g for g in struct.unpack('<%dI' % U(a + 0x1cc), f.read(arr, 4 * U(a + 0x1cc)))}
pads = [p for p in pads if p in gz]; P = {p: V(gz[p] + 0x10) for p in pads}; D = gz[door]
party = [c for c in struct.unpack('<8I', f.read(0x2498dc, 32)) if 0x08800000 < c < 0x0c000000]
state = lambda c: C.cstr(f, U(U(c + 0x2c0) + 0x18), 24) if 0x08800000 < U(c + 0x2c0) < 0x0c000000 else None
ctype = lambda c: struct.unpack('<h', f.read(c + 0xf22, 2))[0]
for o in opt:                                            # crew=TYPE: other characters who go to the pads too (Kashyyyk_A's Wookiees, 67)
    if o.startswith('crew='):                            # they are not placed: they come from where they were kept
        base = U(C.CHARS); party += [c for c in (base + i * C.CSTRIDE for i in range(min(U(C.NCHARS), 64)))
                                     if c not in party and U(c + 0x20c) & 1 and ctype(c) == int(o[5:])]
CREWTYPE = next((int(o[5:]) for o in opt if o.startswith('crew=')), None); CREW = CREWTYPE is not None
print('pads', {p: rd(v) for p, v in P.items()}, 'range2', {p: round(V(gz[p] + 0x40, 1)[0], 4) for p in pads}, 'party', [ctype(c) for c in party], flush=True)
print('area start', [rd(V(c + 0x6c)) for c in party], flush=True)
def creature(c):                                        # the AI packet of a character (packet +0xac -> -> character)
    for v in struct.unpack('<%dI' % (0xf68 // 4), f.read(c, 0xf68)):
        if 0x08800000 < v < 0x0bfffe00:
            try:
                q = U(v + 0xac)
                if 0x08800000 < q < 0x0bfffff0 and U(q) == c and 0x08800000 < U(v + 0x13c) < 0x0c000000: return v
            except Exception: pass
CR = {c: creature(c) for c in party[1:]}; print('packets', ['%x' % (v or 0) for v in CR.values()], flush=True)
def place(c, x, y, z):
    # off the nav link and route it was on, as the engine does when it loses its place (0xd79e4 "on a link" off, 0xd63c8): a placed
    # ally would keep them. With the flag left on, 0x139638 reads through the empty link and the game stops
    if CR.get(c):
        f.write(CR[c] + 0x14a, struct.pack('<H', struct.unpack('<H', f.read(CR[c] + 0x14a, 2))[0] & ~1))
        f.write_u32(CR[c] + 0x140, 0); f.write(CR[c] + 0x10c, bytes([0xff, 0]))
    q = V(c + 0x6c)
    for o in (0x6c, 0x90, 0x9c, 0xa8):
        w = V(c + o); f.write(c + o, struct.pack('<3f', w[0] + x - q[0], w[1] + y - q[1], w[2] + z - q[2]))
def alive():
    for c in party: f.write(c + 0xf35, bytes([4])); f.write(c + 0xed0, struct.pack('<f', 10.0))
def clear(keep=None):
    base = U(C.CHARS)
    for i in range(min(U(C.NCHARS), 64)):
        c = base + i * C.CSTRIDE
        if (CREW or U(c + 0x208) & 1) and c not in party and U(c + 0x20c) & 1 and ctype(c) != keep:
            f.write_u32(c + 0x20c, U(c + 0x20c) & ~1); r = U(c + 0xbb0)
            if 0x08800000 < r < 0x0c000000: f.write(r + 0x5a, struct.pack('<H', struct.unpack('<H', f.read(r + 0x5a, 2))[0] & ~1))      # its controller record back, as the game does (0x132974)
            for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(c + o, struct.pack('<3f', 0, -500.0, 0))
CLEAR = 'clear' in opt; MID = 'mid' in opt
OPEN = next((o[5:].split(',') for o in opt if o.startswith('open=')), [])   # doors LSW1's scripts want open first, in this order
def message(name, value):
    v = U(U(0x25c06c) + 0x10)                            # the engine's script variables (0xdd17c): next +0, name +8, value +0x28
    for k in range(200):
        if not 0x08800000 < v < 0x0c000000: return False
        if C.cstr(f, v + 8, 32) == name: f.write(v + 0x28, struct.pack('<f', value)); return True
        v = U(v)
def frames(o):
    g = U(o + 0x20); r = U(g + 0x14); an = [U(r + 28 * q + 0xc) for q in range(f.read(g + 15, 1)[0])]
    return [round(V(x + 0x4c, 1)[0], 1) for x in an if 0x08800000 < x < 0x0c000000]
if name == 'l1maul_d':                                   # the buttons' platform comes up with the droidekas: level.scp's own order
    print('Ambush', message('Ambush', 1.0)); f.wait_frames(240)
    print('CommanderInCharge', message('CommanderInCharge', 1.0), flush=True)
    for k in range(150):
        f.wait_frames(10); alive(); clear(keep=56)       # all but Darth Maul beaten (NumBaddies 1)
        if k % 15 == 0: print('  ', k, {d: (U(gz[d] + 0x24), frames(gz[d])) for d in OPEN}, rd(V(party[0] + 0x6c)), flush=True)
        if k > 5 and all(U(gz[d] + 0x24) == 2 for d in OPEN): break
    OPEN = []; f.wait_frames(60)
if CLEAR: clear()
if CREW:                                                 # their guards are dead: the scripts free them, then they go to the pads
    base = U(C.CHARS)
    for c in (base + i * C.CSTRIDE for i in range(min(U(C.NCHARS), 64))):
        if c not in party: f.write(c + 0x29b, bytes([1]))
    for k in range(40):
        f.wait_frames(15)
        if not any(state(c) == 'UnderGuard' for c in party): break
    print('crew', [(ctype(c), state(c)) for c in party], flush=True); party = [c for c in party if state(c) not in ('InActive', 'UnderGuard')]
    f.wait_frames(120)
STAND = next((tuple(float(x) for x in o[6:].split(',')) for o in opt if o.startswith('stand=')), None)   # player 1's place to use the Force from
FORCE = next((o[6:] for o in opt if o.startswith('force=')), None)
if FORCE:                                                # LSW1's level.scp keeps the way shut (off_flag=BLOCK) until this is built
    import special_vis as SV
    k = next(k for k in SV.specials(f) if k.lower() == FORCE)
    fr = lambda: round(V(U(SV.specials(f)[k][2] + 0xc4) + 0x4c, 1)[0], 1) if 0x08800000 < U(SV.specials(f)[k][2] + 0xc4) < 0x0c000000 else None
    fp = SV.specials(f)[k][1]; s0 = (SV.specials(f)[k][0], fr())
    if STAND:
        n = ((fp[0] - STAND[0]) ** 2 + (fp[2] - STAND[2]) ** 2) ** .5
        alive(); SV.walk(f, STAND, (STAND[0] + .4 * (fp[0] - STAND[0]) / n, STAND[2] + .4 * (fp[2] - STAND[2]) / n), frames=30)
        f.hold('circle'); f.wait_frames(360); f.hold('circle', False); f.wait_frames(60)
    else:
     for ax, az in ((0, .95), (0, -.95), (.95, 0), (-.95, 0)):
        alive(); SV.walk(f, (fp[0] + ax, fp[1] + 0.1, fp[2] + az), (fp[0] + .45 * ax / .95, fp[2] + .45 * az / .95), frames=48)
        f.hold('circle'); f.wait_frames(300); f.hold('circle', False); f.wait_frames(60)
        if (SV.specials(f)[k][0], fr()) != s0: break
    print('force', k, rd(fp), s0, '->', (SV.specials(f)[k][0], fr()), flush=True)
def hold_open():
    for d in OPEN:
        if U(gz[d] + 0x24) == 0: f.write(gz[d] + 0x8b, bytes([f.read(gz[d] + 0x8b, 1)[0] & ~2])); f.write(gz[d] + 0x77, b'\x01')
al = OPEN
for i, d in enumerate(al):
    OPEN = al[:i + 1]
    for k in range(600):                                 # every frame: the port sets the start mode (+0x77) back
        hold_open(); f.wait_frames(1)
        if U(gz[d] + 0x24) == 2: break
    print('opened', d, 'state', U(gz[d] + 0x24), 'at', rd(V(gz[d] + 0x10)), 'frames', frames(gz[d]), hex(f.read(gz[d] + 0x8b, 1)[0]), flush=True)
OPEN = al
AT = next((tuple(float(x) for x in o[3:].split(',')) for o in opt if o.startswith('at=')), None)
cx = sum(v[0] for v in P.values()) / len(P); cz = sum(v[2] for v in P.values()) / len(P); cy = min(v[1] for v in P.values())
dp = V(D + 0x10); vx, vz = cx - dp[0], cz - dp[2]; n = (vx * vx + vz * vz) ** .5 or 1.0; vx /= n; vz /= n
import base64
FRAME = 0x08804000 + 0x128c7c                            # the engine's per-frame update
def freeze(on):                                          # stop the game between two frames: stopped inside one, a character can
    f.pausing = True                                     # be in the middle of the path code, which reads the link place() clears
    if on:
        f.call('cpu.breakpoint.add', address=FRAME, enabled=True)
        for k in range(2000):
            if f.call('cpu.status').get('stepping'): f.call('cpu.breakpoint.remove', address=FRAME); return
        raise SystemExit('the game does not stop')
    f._send('cpu.resume', {})
    for k in range(50):
        if not f.call('cpu.status').get('stepping'): return
        if k % 5 == 4: f._send('cpu.resume', {})
start = (AT[0], AT[2]) if AT else (cx, cz)
mine = max(pads, key=lambda p: (P[p][0] - start[0]) ** 2 + (P[p][2] - start[1]) ** 2)
mine = next((o[3:] for o in reversed(opt) if o.startswith('p1=')), mine); print('player 1 on', mine, {p: rd(P[p]) for p in pads}, flush=True)
alive(); f.teleport(P[mine][0], P[mine][1] + 0.12, P[mine][2], hold=0.05)   # once, and first: he must be able to stay there among the allies
freeze(True)
for j, c in enumerate(party[1:]):
    if CREW and ctype(c) == CREWTYPE: continue
    s = (0.25 if MID else 0.45) * (j - (len(party) - 2) / 2); r = 0.25 if MID else 1.5
    if AT: place(c, AT[0] + s * 0.2, AT[1] + 0.1, AT[2])
    else: place(c, cx + r * vx - s * vz, cy + 0.15, cz + r * vz + s * vx)
print('start', [(rd(V(c + 0x6c)), state(c)) for c in party], flush=True)
import fast
seconds = lambda: f.ticks() / fast.TICKS_PER_FRAME / 60       # game seconds
big = []; top = 0.0; slow = 0.0; opened = None; last = {}; off = 0.0
print('before: door', U(D + 0x24), 'pads', [U(gz[p] + 0x24) for p in pads], flush=True)
prev = {c: V(c + 0x6c) for c in party[1:]}; t0 = seconds(); when = [t0]; old = dict(prev)
before = [p for p in pads if p != mine and U(gz[p] + 0x24)]
flat = lambda q, p: ((q[0] - P[p][0]) ** 2 + (q[2] - P[p][2]) ** 2) ** .5
def look():
    """one sample: how far each ally moved since the last one (the game runs on; all places in one request)"""
    global top, slow
    now = seconds(); dt = max(now - when[0], 1 / 60); when[0] = now
    r = f.call_many([('memory.read', dict(address=c + 0x6c, size=12)) for c in party[1:]])
    for c, a in zip(party[1:], r):
        q = struct.unpack('<3f', base64.b64decode(a['base64'])); st = sum((q[i] - prev[c][i]) ** 2 for i in range(3)) ** .5
        if min(flat(q, p) for p in pads) < 1.0:
            slow = max(slow, dt if st > 0.3 else 0)
            if st > 0.15 + 3.0 * dt or (dt > 0.12 and st > 0.4): big.append((round(now - t0, 2), ctype(c), round(st, 2), round(dt, 3), state(c)))
        prev[c] = q; top = max(top, st / dt)
    return now - t0
def where():
    for c in party[1:]:
        q = prev[c]; pd = min(pads, key=lambda p: flat(q, p)); last[c] = (pd, round(flat(q, pd), 3), round(q[1] - P[pd][1], 2), U(gz[pd] + 0x24))
    return [(ctype(c), state(c)) + last[c] for c in party[1:]]
f.write(f.sym('l1dt_fired'), bytes(4 * (len(pads) + 1)))
freeze(False); f.pausing = False
shown = checked = -9.0; low = {}
while True:
    t = look(); is_open = U(D + 0x24); off = max(off, flat(V(party[0] + 0x6c), mine))
    if t - shown >= 1.5 or t - checked >= 0.5: freeze(True)  # the game waits while more is read and written
    if t - shown >= 1.5: shown = t; print(' %4.1f' % t, 'door', is_open, 'pads', [U(gz[p] + 0x24) for p in pads], where(), flush=True)
    for c in party[1:]:
        if c not in low and prev[c][1] < cy - 1.2: low[c] = t; print('  %.1f' % t, ctype(c), 'is below the pads at', rd(prev[c]), 'from', rd(old[c]), flush=True)
    old = dict(prev)
    if is_open and opened is None: opened = round(t, 1)
    if t >= (secs if opened is None else opened + 3): break
    if t - checked >= 0.5:
        checked = t; CLEAR and clear(); hold_open(); alive()
        for c in party[1:]:                              # one that jumped far away on a script started before
            q = prev[c]
            if t < 5 and not AT and not CREW and (q[0] - cx) ** 2 + (q[2] - cz) ** 2 > 9: place(c, cx + 0.2 * vx, cy + 0.15, cz + 0.2 * vz); prev[c] = V(c + 0x6c); print('  put back', ctype(c), round(t, 1))
    if f.pausing: freeze(False); f.pausing = False
    f.wait_frames(1)
if f.pausing: freeze(False); f.pausing = False
where()
if U(f.sym('l1dt_fired')) == D:                          # the port's own record, taken in the frame the trigger fired
    who = {p: next((ctype(c) for c in party[1:] if c == U(f.sym('l1dt_fired') + 4 + 4 * i)), None) for i, p in enumerate(pads) if p != mine}
else: who = {}
print('end door', opened, [(ctype(c), state(c), rd(prev[c])) + last[c] for c in party[1:]], flush=True)
reach = V(gz[mine] + 0x40, 1)[0] ** .5
ok = [bool(who) and sum(v is not None for v in who.values()) >= NEED - 1, not big and not before, opened is not None, off < 1.1 * reach]
print('1 pads pressed by allies', who, 'needed', NEED - 1, '| 2 placed', big[:4], 'top speed %.1f, longest step over 0.3 took %.3f s, pads down before %s' % (top, slow, before), '| 3 door opens after', opened, '| 4 player 1 at most %.3f off (reach %.2f)' % (off, reach))
near = [U(f.sym('l1dt_near') + 4 * i) for i in (0, 1)]; ok.append(MARK or (near[1] <= 1 and near[0] >= NEAR))
print('5 the last pad was found after %d calls; %d pads on the ally\'s own or a neighbouring link, after at most %d' % (U(f.sym('l1dt_steps')), *near))
print('RESULT', name, 'short' if SHORT else 'mark' if MARK else 'rate' if RATE else 'zero' if ZERO else 'fixed', 'PASS' if all(ok) else 'FAIL', ok, flush=True)
__import__('killmine').killmine(); sys.exit(0 if all(ok) else 1)
