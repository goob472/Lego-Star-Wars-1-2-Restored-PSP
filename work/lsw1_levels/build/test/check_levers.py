"""Negotiations_A (area 199): the timed purple Force levers (#23). PASS/FAIL.

Each lever handle_LOD35..40 (LSW1 type 9, back after 30 s) is the trigger of a reset_anims gadget that turns its purple
lights on (sfx SwLever). LSW1 (0x294ffc) plays it once and rewinds it only when the lever is back; the PSP reset it as soon
as it came to rest and the lever, still done, started it again: the lights restarted and SwLever played every second or so
(lsw1_obsfx.c rs_frame takes the PSP's reset_anims bit off while a trigger is done). All six done at once reveal
the minikit (group 1, lsw1_area_ep1.c lsw1_a199_frame, LSW1 0x2419xx).
The check: P1 (a Jedi) faces each lever and holds circle (Force) until its record is done (all six within the 30 s). While
a lever is done its gadget may not fall back to state 0 (no replay) and must be at rest (2); every gadget plays exactly
once; group 1 (the minikit) is revealed (GAMEL1_revealed, 0x387df0). Then, once the levers are back, every gadget must be at 0 again (lights off) and stay there."""
import os, sys, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, special_vis as SV
from door_walk import walk
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
REVEALED = 0x387df0                                        # GAMEL1_revealed u8[128] (game_syms_area.txt)
f.write_u32(S['from_diner'], next(l['id'] for l in C.man['levels'] if 199 in l['areas']))
f.write_u32(lt.NEXT_LEVEL, 199); print('reached', lt.wait_area(f, 199, 300, presses_max=0), flush=True); f.wait_frames(200)
rv0 = f.read(REVEALED + 1, 1)[0]; print('revealed at start', f.read(REVEALED, 16).hex(), flush=True)
base = U(C.CHARS)                                          # test assist: enemies out of play
for i in range(min(U(C.NCHARS), 64)):
    c = base + i * C.CSTRIDE
    if U(c + 0x208) & 1:
        f.write_u32(c + 0x20c, U(c + 0x20c) & ~1)
        for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(c + o, struct.pack('<3f', 0.0, -500.0, 0.0))
a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
rec = {C.cstr(f, U(bp + 200 * i + 8), 20): bp + 200 * i for i in range(min(bn, 400))}
SP = SV.specials(f); byptr = {v[2]: k for k, v in SP.items()}
n = U(a + 0x1cc); gizl = struct.unpack('<%dI' % n, f.read(U(a + 0x250), 4 * n))
def first_obj(g):
    grp = U(g + 0x20)
    if not grp or not f.read(grp + 0xf, 1)[0]: return None
    w = struct.unpack('<7I', f.read(U(grp + 0x14), 0x1c)); nm = [byptr.get(x) for x in w if x in byptr]
    return nm[0] if nm else None
LEV = [('handle_LOD35', 'purple_light_off_LOD6'), ('handle_LOD36', 'purple_light_off_LOD7'), ('handle_LOD37', 'purple_light_off_LOD10'),
       ('handle_LOD38', 'purple_light_off_LOD11'), ('handle_LOD39', 'purple_light_off_LOD14'), ('handle_LOD40', 'purple_light_off_LOD15')]
gz = {first_obj(g): g for g in gizl}
G = [gz.get(o) for h, o in LEV]; R = [rec.get(h) for h, o in LEV]
print('gizmos', [hex(g) if g else None for g in G], 'records', [hex(r) if r else None for r in R], flush=True)
done = lambda r: U(r + 0x20) & 0x101 != 0
state = lambda g: U(g + 0x24)
fell = [0] * 6; played = [0] * 6; prev = [state(g) if g else 0 for g in G]
def sample():
    for i, g in enumerate(G):
        s = state(g)
        if s and not prev[i] or s == 1 and prev[i] == 2: played[i] += 1   # every start, 2 -> 1 (no stop at 0) included
        if not s and prev[i] and done(R[i]): fell[i] += 1
        prev[i] = s
def wait(frames):
    for _ in range(frames): sample(); f.wait_frames(1)
ok = None not in G and None not in R and not any(done(r) for r in R) and rv0 == 0
if ok:
    cx = sum(SP[h][1][0] for h, o in LEV) / 6          # the levers face the middle of the hallway
    order = list(range(6))[::-1] if os.environ.get('LV_REVERSE') else list(range(6))
    for i in order:                                        # pull each lever: face it from the middle and hold the Force
        h, o = LEV[i]
        p = SP[h][1]; ux = 1 if cx > p[0] else -1
        ways = ((0.95, 0.2), (1.2, 0.7)) if ux > 0 else ((1.2, 0.7), (0.95, 0.2))   # two ways up to it: one faces it
        for st, gl in ways + ways:
            walk(f, (p[0] + st * ux, p[1] + 0.05, p[2]), (p[0] + gl * ux, p[2]), frames=32)
            f.hold('circle')
            for _ in range(24):                            # up to ~200 frames of Force
                sample(); f.wait_frames(8)
                if done(R[i]): break
            f.hold('circle', False)
            if done(R[i]): break
        print(h, 'at', [round(x, 2) for x in p], 'done', done(R[i]), 'P1', lt.pos(f), 'frame', U(0x25b104), flush=True)
    wait(20)
    held = [done(r) for r in R]; st = [state(g) for g in G]; rv = f.read(REVEALED + 1, 1)[0]
    print('after the last pull: done', held, 'states', st, 'played', played, 'fell back', fell, 'group 1 revealed', rv, flush=True)
    r1 = all(st[i] == 2 for i in range(6) if held[i]) and played == [1] * 6 and not any(fell) and rv == 1
    k = 0
    while k < 3000 and any(done(r) for r in R): wait(10); k += 10
    wait(120)
    st2 = [state(g) for g in G]; print('levers back after', k, 'frames; states', st2, 'played', played, flush=True)
    r2 = not any(done(r) for r in R) and st2 == [0] * 6 and played == [1] * 6
    res = r1 and r2
else:
    res = False
__import__('killmine').killmine()
print('RESULT:', 'PASS' if res else 'FAIL', flush=True)
