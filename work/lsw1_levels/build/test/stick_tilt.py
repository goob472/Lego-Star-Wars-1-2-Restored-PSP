"""Issue #25: a full diagonal tilt of the stick runs, as on LSW1's PS2 pad (lsw1_moves.c lsw1_stick_tilt_pre, wrap 0x102d98).

The engine chooses tiptoe / walk / run from the stick's tilt (0x102650: < 0.2 still, < 0.5 tiptoe, < 0.8 walk, else run).
It took the tilt as max(|x|, |z|), made for the PS2 pad whose diagonal reaches (1, 1); the PSP stick's round gate stops at
about (0.71, 0.71), so a full diagonal only walked, for every character. Read here for player 1 (a new game, the Cantina):
the speed the engine asks for (pad record, char +0xbb0 -> +0x28) against the character's own tiptoe / walk / run values
(char +0x64 -> +0x20 -> +8 / +0xc / +0x10), and the top ground speed reached (velocity, char +0x78 / +0x80),
straight against diagonal (walls can cut a run short, so not the distance).
usage: python stick_tilt.py"""
import os, sys
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("try:\n    print('save loaded'")])
res = []
D = 0.7071


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-44s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def speeds(p):
    rec = f.read_u32(f.read_u32(p + 0x64) + 0x20)
    return {'tiptoe': round(f.read_f32(rec + 8), 3), 'walk': round(f.read_f32(rec + 0xc), 3), 'run': round(f.read_f32(rec + 0x10), 3)}


def hold(p, home, x, y, frames=40):
    """the speed asked for while the stick is held at (x, y), and the top ground speed reached in `frames` frames"""
    f.teleport(*home, hold=0.3); f.stick(0, 0); f.wait_frames(20)
    pad = f.read_u32(p + 0xbb0); f.stick(x, y); f.wait_frames(10)
    asked, top = [], 0.0
    for _ in range(frames // 5):
        f.wait_frames(5); asked.append(round(f.read_f32(pad + 0x28), 3))
        top = max(top, (f.read_f32(p + 0x78) ** 2 + f.read_f32(p + 0x80) ** 2) ** .5)
    f.stick(0, 0); f.wait_frames(10)
    return max(set(asked), key=asked.count), round(top, 3)


try:
    f.wait_frames(120); p = f.player(); home = [f.read_f32(p + o) for o in (0x6c, 0x70, 0x74)]
    sp = speeds(p); print('player 1 char', int.from_bytes(f.read(p + 0xf22, 2), 'little'), sp, flush=True)
    name = lambda v: next((k for k, s in sp.items() if abs(s - v) < 1e-3), v)
    # 'full up' last: from home it runs to the Cantina's pads, where the headless Mac run stops taking input (#53)
    cases = [('full right', 1, 0, 'run'), ('full diagonal up-right', D, D, 'run'),
             ('full diagonal down-left', -D, -D, 'run'), ('full diagonal up-left', -D, D, 'run'),
             ('about half right (0.6)', 0.6, 0, 'walk'), ('half diagonal (0.45, 0.45)', 0.45, 0.45, 'walk'),
             ('low right (0.4)', 0.4, 0, 'tiptoe'), ('full up', 0, 1, 'run')]
    dist = {}
    for label, x, y, want in cases:
        asked, d = hold(p, home, x, y); dist[label] = d
        check('%s -> %s' % (label, want), name(asked) == want, asked=asked, gait=name(asked), top_speed=d)
    st, dg = dist['full right'], dist['full diagonal up-right']
    check('full diagonal reaches the speed of full straight', st > 0 and abs(dg - st) / st < 0.05, straight=st, diagonal=dg)
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))
