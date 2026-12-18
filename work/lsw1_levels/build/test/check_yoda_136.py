"""Issue #136: Yoda in the Diner and in LSW1's levels. PASS/FAIL from memory.

2. The Diner (entered by the pause menu of a fresh start, as a player does): LSW1's movement values are on (lsw1_moves_on = 1, Yoda's walk /
   run 0.902 / 1.66, LSW1 chars/yoda/yoda.txt) and the area's effects hold YODA_HOVER_01 (the dust LSW1 draws under Yoda
   while he hovers, LSW1 0x289320, src/lsw1_fx.c) and JAR_JUMP, both found by lsw1_fx.c (fx_idx). His hover chair is
   another model (the Saucer), drawn with him: check_chair_163.py.
1. Kashyyyk_A (area 282, Yoda is player 1): his ground speed follows his lightsabre as LSW1 0x272ad0 has it (Yoda = LSW1
   character 0xf): sabre away (+0x7b0 = 0) -> tiptoe speed (0.144, his walk with the stick); sabre out -> run (1.66).
   This is why he is much faster in the Count Dooku fight (sabre out) than in the Diner (sabre away).
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_yoda_136.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-44s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def yoda_vals():
    p = U(U(U(0x25bec8) + 0x20) + 5 * 0x48 + 0x20)
    return {k: round(f.read_f32(p + o), 3) for k, o in (('tiptoe', 8), ('walk', 0xc), ('run', 0x10))}


def effects():
    t = U(U(lt.CUR_AREA) + 0x13c); n = U(t + 4); e = U(t + 8)
    return {C.cstr(f, e + i * 0x14 + 4, 16) for i in range(n) if U(e + i * 0x14) != 0xffffffff}


def ground(p, home, pre=None):
    """top ground speed over 60 frames of a full stick, from the same spot"""
    f.release_all(); f.teleport(*home, hold=0.3); f.wait_frames(30)
    if pre: pre()
    f.stick(1, 0); top = 0.0
    for _ in range(12):
        f.wait_frames(5); top = max(top, (f.read_f32(p + 0x78) ** 2 + f.read_f32(p + 0x80) ** 2) ** .5)
    f.release_all(); f.wait_frames(10)
    return round(top, 3)


try:
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    # ---- 1. Kashyyyk_A: Yoda is player 1
    AREA = 282; lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(12):
        if U(G(0x25c49c)) != 1 and k > 1: break
        f.press('start'); f.wait_frames(30)
    for k in range(600):       # area started (next level cleared) and its player 1 spawned, not the Diner's
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(240)
    p = U(0x2498dc); pid = struct.unpack('<h', f.read(p + 0xf64, 2))[0]
    check('Kashyyyk_A: player 1 is Yoda', pid == 5, behaves_as=pid)
    for k in range(40):        # the area's intro cuts (ep3_kashyyyk_intro1, intro2) hold him: wait until the stick moves him
        a0 = struct.unpack('<3f', f.read(p + 0x6c, 12)); f.stick(1, 0); f.wait_frames(20); f.stick(0, 0); f.wait_frames(20)
        a1 = struct.unpack('<3f', f.read(p + 0x6c, 12))
        if abs(a1[0] - a0[0]) + abs(a1[2] - a0[2]) > 0.01: break
        if k % 4 == 3: f.press('start'); f.wait_frames(30)
    home = struct.unpack('<3f', f.read(p + 0x6c, 12)); v = yoda_vals()
    away = ground(p, home)
    def draw(): f.press('square'); f.wait_frames(8)
    out = ground(p, home, draw)
    check('sabre away: tiptoe speed (LSW1 0x272ad0)', abs(away - v['tiptoe']) < 0.02, top=away, tiptoe=v['tiptoe'])
    check('sabre out: run speed', abs(out - v['run']) < 0.05, top=out, run=v['run'])
    # ---- 2. the Diner, by the pause menu of a fresh start (a level's pause menu lists other entries)
    __import__('killmine').killmine(); f = C.start(); U = f.read_u32
    for k in range(600):
        if f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(60)
    f.press('start'); f.wait_frames(50); idx = U(S['lsw1_pd_index'])
    for _ in range(min(idx, 9)): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(30); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == 59 and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    f.wait_frames(120)
    check('in the Diner', lt.area(f) == 59, area=lt.area(f))
    v = yoda_vals()
    check('Diner: LSW1 movement values on', U(S['lsw1_moves_on']) == 1 and v['walk'] == 0.902 and v['run'] == 1.66, **v)
    fx = {x.lower() for x in effects() if x}
    check('Diner: YODA_HOVER_01 and JAR_JUMP loaded', {'yoda_hover_01', 'jar_jump'} <= fx, n=len(fx))
    idx = [struct.unpack('<i', f.read(S['fx_idx'] + 4 * i, 4))[0] for i in range(2)]
    check('Diner: lsw1_fx.c finds both', all(i >= 0 for i in idx), fx_idx=idx)
    print('RESULT: %s (%d of %d checks)' % ('PASS' if all(res) else 'FAIL', sum(res), len(res)), flush=True)
finally:
    __import__('killmine').killmine()
