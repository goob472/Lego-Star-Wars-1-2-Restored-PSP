"""Issue #174 with two consoles (ad-hoc, both clients launched by tools/harness/coop.py launch): the right stick of either player.
The game's camera averages the sticks of the players (0x106204, as the PS2's), so one stick held right turns by 15 / 2 = 7.5
degrees, both by 15, on both consoles alike; the session stays healthy. PASS/FAIL from memory.
Run on macOS with two headless PPSSPP 2.0 (--instance=1 / 2 --realtime) and PPSSPP's own relay server (ext/aemu_postoffice).
usage: KEEP_EMU=1 coop.py launch GAME_FOLDER, coop_rstick_174.py OUT, coop.py kill"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "coop_checks.py"), encoding="utf-8").read()
exec(compile(src.split("import hashlib\n", 1)[0], "coop_checks:join", "exec"))
CAM, res = 0x36ed00, []


def sticks(a, b):
    for f, x in ((p1, a), (p2, b)): f.call('input.analog.send', stick='right', x=float(x), y=0.0)
    time.sleep(6)
    out = []
    for f in ps:
        base = f.read_u32(0x2498dc), f.read_u32(0x2498e0)
        human = [bool(c and f.read_u32(c + 0x20c) & 0x80) for c in base]
        out.append((round(struct.unpack('<f', f.read(0x08804000 + CAM + 0x218, 4))[0] * 360 / 65536, 2), human,
                    [f.read(f.read_u32(f.read_u32(c + 0xbb0)) + 0x90, 1)[0] if c else None for c in base]))
    return out


for name, a, b, want in (('nobody', 0, 0, 0), ('player 1', 1, 0, 7.5), ('player 2', 0, 1, 7.5), ('both', 1, 1, 15), ('one each way', 1, -1, 0), ('let go', 0, 0, 0)):
    r = sticks(a, b); ok = all(abs(x[0] - want) < 0.3 for x in r) and healthy(); res.append(ok)
    print('%-14s wants %4.1f %s %s' % (name, want, 'ok' if ok else 'WRONG', r), flush=True)
print('PASS' if R['connect'] and all(res) else 'FAIL', R, res, net(), flush=True)
