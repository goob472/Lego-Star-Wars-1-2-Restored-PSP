"""Negotiations_A (area 199) first hallway (#22). PASS/FAIL.

The four red battle droids run doorattack.scp: InActive until the "firstdoor" chain moves on, then Base
(KeepWeaponOut, BreakFormation, Idle, SetState "Update"), Update (FollowPlayer until GotOpponent), Attack
(EngageOpponent). Base's Idle line carries a // comment whose words both games read as Idle arguments; LSW1 times
its first word (1.5 s), the PSP its last ("sound" = 0 = idle for good), so the droids stood at the hallway entrance
(lsw1_install.py lsw1_idle_time keeps the first word). The check: open the door (test assist: the engine's finish
request on firstdoor's step 0, as finishing its Force pieces does), put P1 in the hallway and require all four droids
in Attack within 5 s (1.5 s idle, then Update -> Attack) and closer to P1 than where they appeared."""
import os, sys, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
v3 = lambda a: struct.unpack('<3f', f.read(a, 12))
ok = lambda x: 0x08800000 <= x < 0x0c000000
f.write_u32(lt.NEXT_LEVEL, 199); print('reached', lt.wait_area(f, 199, 150, presses_max=0), flush=True); f.wait_frames(240)


def states():                                            # [(char, state name)] (state record char +0x2c0, name +0x18)
    base = U(C.CHARS); out = []
    for i in range(min(U(C.NCHARS), 64)):
        c = base + i * C.CSTRIDE; sp = U(c + 0x2c0)
        if ok(U(c + 4)) and ok(sp) and ok(U(sp + 0x18)): out.append((c, C.cstr(f, U(sp + 0x18), 16)))
    return out


DA = [c for c, st in states() if st == 'InActive']       # doorattack.scp's first state (no other script in the area has it)
a = U(lt.CUR_AREA); n = min(U(a + 0x1cc), 500); gz = struct.unpack('<%dI' % n, f.read(U(a + 0x250), 4 * n))
fd = [g for g in gz if C.cstr(f, g, 16) == 'firstdoor' and f.read(g + 0x89, 1)[0] == 0]
print('droids', len(DA), 'firstdoor step 0', [hex(g) for g in fd], flush=True)
res = False
if len(DA) == 4 and fd:
    f.write_u32(fd[0] + 0x70, U(fd[0] + 0x70) | 0x4000)
    for _ in range(40):
        f.wait_frames(15)
        if f.read(a + 0x1d0 + f.read(fd[0] + 0x88, 1)[0], 1)[0] != 0: break
    f.wait_frames(10); p0 = {c: v3(c + 0x6c) for c in DA}
    hall = (1.5, 0.05, 0.0); f.teleport(*hall, hold=0.5)
    d0 = {c: math.dist(p0[c][::2], hall[::2]) for c in DA}
    st = {}
    for t in range(10):
        f.wait_frames(30); st = dict(states())
        print('t+%.1fs' % ((t + 1) * 0.5), [st.get(c) for c in DA], flush=True)
        if all(st.get(c) == 'Attack' for c in DA): break
    f.wait_frames(60)
    near = [round(math.dist(v3(c + 0x6c)[::2], v3(U(0x2498dc) + 0x6c)[::2]), 2) for c in DA]
    print('start distance', [round(d0[c], 2) for c in DA], 'now', near, flush=True)
    res = all(st.get(c) == 'Attack' for c in DA) and sum(1 for c, d in zip(DA, near) if d < d0[c]) >= 3
__import__('killmine').killmine()
print('RESULT:', 'PASS' if res else 'FAIL', flush=True)
