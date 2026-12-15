"""Issue #71: no slowdown in the Diner when the camera turns right, towards Dexter's counter.

LSW1's Diner scene (map_e) holds all its rooms far apart (main room at the origin, Episode I-III rooms and the
outside 80-200 units away); with LSW1's farclip of 218 every other room in front of the camera passed the visibility
test (BOOT 0x13bc8) and was drawn behind the walls. Facing the counter (+x) that was 373 scene entries, ~21 000 GE draws and ~170 000 vertices a
frame, over the frame budget. The Diner's gameplay farclip is now 60 (diner_install.diner_farclip).
Steps: new game in the Cantina, every character unlocked, the Diner through the pause menu; player 1 at the spawn,
then at (-8.35, 0.8) on the way to the counter (the camera then looks along +x); per place the debugger's GE stats
(gpu.stats.get: draws, vertices) and emulated time over ~100 frames, and the visible-entry bitfield the visibility
pass leaves for the frame (scene +0x30 / +0x34 by +0x74 bit 0x8000, 2 bits per entry, read at 0x14280).
PASS: facing the counter under 12 000 draws and at most 120 visible entries; at the spawn under 5 000 draws. Lower
bounds guard against a misread (no stats, a wrong bitfield): over 1 000 draws and some vertices at both places, at
least 40 visible entries facing the counter (the main room's own, measured 53). (The
emulated frame time is printed only: in a headless run it does not reliably show the GE load.)
usage: python diner_drawcost.py"""
import os, sys, re, json, struct, base64
import time as wall
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("def obs():")])
B = 0x08804000
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-50s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def sample(n=6):
    """per-frame averages over n-1 intervals of 20 frames: draws, vertices, emulated microseconds"""
    G = []
    for _ in range(n):
        i = f.call('gpu.stats.get').get('info', ''); us = f.call('cpu.status').get('us', 0)
        G.append((f.read_u32(0x25b104), us, [int((re.findall(q, i) or [-1])[0]) for q in (r'Draw: (\d+)', r'Vertices: (\d+)')]))
        f.wait_frames(20)
    d = [(y[0] - x[0], y[1] - x[1], [q - r for q, r in zip(y[2], x[2])]) for x, y in zip(G, G[1:])]
    d = [x for x in d if x[0] > 0 and all(q >= 0 for q in x[2])]
    fr = sum(x[0] for x in d) or 1
    return dict(draws=round(sum(x[2][0] for x in d) / fr), verts=round(sum(x[2][1] for x in d) / fr), ms=round(sum(x[1] for x in d) / fr / 1000.0, 2))


def tx(ev, **q): f.ws.send(json.dumps(dict(q, event=ev, ticket=ev)))
def rx(ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m


def visible():
    """entries the visibility pass marked this frame (stops once after it, at 0x14280: fp = the scene)"""
    A = B + 0x14280
    tx('cpu.stepping'); rx('cpu.stepping')
    tx('cpu.breakpoint.add', address=A, enabled=True); rx('cpu.breakpoint.add')
    tx('cpu.resume'); f.ws.settimeout(5)
    while rx('cpu.stepping')['pc'] != A: tx('cpu.resume')
    tx('cpu.getAllRegs'); r = rx('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
    def rd(a, n): tx('memory.read', address=a, size=n); return base64.b64decode(rx('memory.read')['base64'])
    u = lambda a: struct.unpack('<I', rd(a, 4))[0]
    sc = g['fp']; cnt = u(sc + 0x10); bits = u(sc + 0x30 + 4 * ((u(sc + 0x74) >> 15) & 1))
    raw = rd(bits, (cnt + 3) // 4)
    tx('cpu.breakpoint.remove', address=A); rx('cpu.breakpoint.remove'); tx('cpu.resume'); wall.sleep(0.3)
    f.ws.settimeout(0.3)
    try:
        while True: f.ws.recv()
    except Exception: pass
    f.ws.settimeout(10)
    return [e for e in range(cnt) if (raw[e >> 2] >> ((e & 3) * 2)) & 3], cnt


try:
    for k in range(8): f.write_u32(S['lsw1_save_unl'] + 4 * k, 0xffffffff)
    enter(); f.wait_frames(300)
    check('in the Diner', lt.area(f) == 59, area=lt.area(f))
    y = f.read_f32(f.player() + 0x70)
    R = {}
    for lab, (x, z) in (('spawn', (-12.18, 0.5)), ('counter', (-8.35, 0.8))):
        f.teleport(x, y + 0.05, z, hold=0.4); f.wait_frames(90)
        st = sample(); v, n = visible(); R[lab] = (st, len(v))
        print('  %-8s %s visible entries %d of %d' % (lab, st, len(v), n), flush=True)
    check('GE stats read', all(R[k][0]['draws'] > 1000 and R[k][0]['verts'] > 0 for k in R), stats={k: R[k][0] for k in R})
    check('counter: the room itself is visible (40+ entries)', R['counter'][1] >= 40, entries=R['counter'][1])
    check('spawn: under 5000 draws a frame', R['spawn'][0]['draws'] < 5000, draws=R['spawn'][0]['draws'])
    check('counter: under 12000 draws a frame', R['counter'][0]['draws'] < 12000, draws=R['counter'][0]['draws'], verts=R['counter'][0]['verts'])
    check('counter: at most 120 visible scene entries', R['counter'][1] <= 120, entries=R['counter'][1])
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))
