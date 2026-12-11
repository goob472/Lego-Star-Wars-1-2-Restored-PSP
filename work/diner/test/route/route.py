r"""Diner route test (the owner asked for it, 2026-12-07): New Game -> Cantina -> teleport onto the walkway door
(door_bridge) -> Mos Eisley A (FR) -> warp to area D -> teleport across the Falcon's door_finish_in -> Dexter's Diner.
usage: tools\venv\Scripts\python.exe work\diner\test\route\route.py <game folder> <out dir> [--shots-only-hub]
Uses its own emulator (tools\harness\fast.py, port 45011)."""
import json, os, struct, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'harness'))
from fast import Fast, HarnessError
import splines
# NORMAL SPEED (the owner, 2026-12-07): never fast-forward in route tests
_wf = Fast.wait_frames
Fast.wait_frames = lambda self, n, timeout=30, fast=None: _wf(self, n, timeout=max(timeout, n / 25 + 15), fast=False)
_wu = Fast.wait_until
Fast.wait_until = lambda self, pred, timeout=30.0, poll=0.05, desc="condition", fast_after=None: _wu(self, pred, timeout, poll, desc, fast_after=None)
Fast.fast = lambda self, on=True: None

CUR_AREA, NEXT_LEVEL = 0x0025c4a0, 0x0025c420
HUB, MOS_A, MOS_D, DINER = 176, 20, 23, 59
game, out = (os.path.abspath(sys.argv[1]), sys.argv[2]) if len(sys.argv) > 2 else (None, None)
if out: os.makedirs(out, exist_ok=True)
log = []; T0 = time.time()
def note(step, ok, **kw):
    kw.update(step=step, ok=ok, t=round(time.time() - T0, 1)); log.append(kw); print(json.dumps(kw), flush=True)
def area(f):
    p = f.read_u32(CUR_AREA)
    return f.read_u32(p + 0x11c) if 0x08800000 <= p < 0x0a000000 else -1
def pos(f):
    p = f.player(); return [round(v, 3) for v in (f.read_f32(p + 0x6c), f.read_f32(p + 0x70), f.read_f32(p + 0x74))]
def shot(f, name):
    for k in range(3):
        try: return f.shot(os.path.join(out, name + '.png'))
        except Exception as e:
            print('shot %s failed (%s), retry %d' % (name, e, k + 1), flush=True); time.sleep(1)
def wait_area(f, want, timeout):
    """Wait for area `want` with player 1 spawned; presses cross now and then (skips text/cutscenes)."""
    t = time.time(); k = 0; presses = 0
    while time.time() - t < timeout:
        f.wait_frames(30, fast=True)
        if area(f) == want and f.player() > 0x08800000 and f.read_u32(NEXT_LEVEL) == 0xffffffff:
            f.wait_frames(120); return True
        k += 1
        # skip text/cutscene screens only while NOT in a level (player gone), at most 3 presses
        if k % 6 == 0 and f.player() < 0x08800000 and presses < 3: f.press("start", wait=False); presses += 1
    return False

def walk_across(f, px, pz, sign, want, shotname):
    """Stand 0.3 before the plane x=px (sign=+1: walking +x), find the stick direction that moves +x*sign, walk
    until the game sets the next area (door fired) or 4 s pass. Returns NEXT_LEVEL."""
    f.teleport(px - sign * 0.3, 0.05, pz, hold=0.4); f.wait_frames(20)
    best = None
    for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
        x0 = pos(f)[0]; f.walk(sx, sy, 6); dxm = (pos(f)[0] - x0) * sign
        f.teleport(px - sign * 0.3, 0.05, pz, hold=0.2); f.wait_frames(5)
        if best is None or dxm > best[0]: best = (dxm, sx, sy)
    _, sx, sy = best
    f.stick(sx, sy); t = time.time(); nl = 0xffffffff; shot_done = False
    while time.time() - t < 4:
        f.wait_frames(4, fast=False); nl = f.read_u32(NEXT_LEVEL)
        if not shot_done and pos(f)[0] * sign > (px - 0.1) * sign: shot(f, shotname); shot_done = True
        if nl != 0xffffffff or area(f) == want: break
    f.stick(0, 0)
    return nl

def walk_toward(f, a, b, want):
    """Stand at a, walk toward b (stick direction found by trial), stop when the game sets the next area."""
    import math
    f.teleport(*a, hold=0.4); f.wait_frames(20)
    vx, vz = b[0] - a[0], b[2] - a[2]; L = math.hypot(vx, vz); vx, vz = vx / L, vz / L
    best = None
    for k in range(8):
        sx, sy = math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)
        p0 = pos(f); f.walk(sx, sy, 6); p1 = pos(f)
        gain = (p1[0] - p0[0]) * vx + (p1[2] - p0[2]) * vz
        f.teleport(*a, hold=0.2); f.wait_frames(5)
        if best is None or gain > best[0]: best = (gain, sx, sy)
    f.stick(best[1], best[2]); t = time.time(); nl = 0xffffffff
    while time.time() - t < 5:
        f.wait_frames(4, fast=False); nl = f.read_u32(NEXT_LEVEL)
        if nl != 0xffffffff or area(f) == want: break
    f.stick(0, 0)
    return nl

def main():
    global T0
    T0 = time.time()
    f = Fast.launch(game=game)
    try:
        f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240)
        f.press("up"); f.wait_frames(15)                                   # New Game
        f.press("cross")
        f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=180, poll=0, desc="spawn", fast_after=0)
        f.wait_frames(200); shot(f, '01_hub_newgame')
        note('new game -> hub', area(f) == HUB, area=area(f), pos=pos(f))
        tot0 = [f.read_u32(0x383880), f.read_u32(0x383884)]; note('stud totals in hub', True, totals=tot0)

        door = splines.find(os.path.join(ROOT, 'work/diner/build/bridge5/map.psc'), 'door_bridge')
        dx = door[0][0]; dz = (door[0][2] + door[2][2]) / 2
        for i, (x, name) in enumerate(((dx - 1.0, '02_tip_back'), (dx - 0.45, '03_tip_edge'))):
            f.teleport(x, 0.05, dz, hold=0.5); f.wait_frames(60); shot(f, name)
            note('teleport ' + name, area(f) == HUB, pos=pos(f))
        if '--shots-only-hub' in sys.argv: raise SystemExit
        nl = walk_across(f, dx, dz, +1, MOS_A, '04_on_walkway')
        if os.environ.get('CTOR_AT_A'):
            f.pausing = True; BPA = 0x1b45e8 + 0x08804000; f.call("cpu.breakpoint.add", address=BPA, enabled=True)
            names = []; t = time.time()
            while time.time() - t < 40 and len(names) < 30:
                st = f.call("cpu.status")
                if st.get("stepping"):
                    a3 = f.call("cpu.getReg", name="a3")["uintValue"]
                    nm = f.read(a3, 24).split(bytes(1))[0].decode('latin-1', 'replace') if 0x08800000 <= a3 < 0x0a000000 else hex(a3)
                    names.append(nm); f.call("cpu.resume")
                time.sleep(0.02)
            f.call("cpu.breakpoint.remove", address=BPA)
            note('ctor calls at Mos Eisley A', True, calls=names); raise SystemExit
        note('walk across door_bridge', nl == MOS_A or area(f) == MOS_A, next_level=nl, pos=pos(f))
        ok = wait_area(f, MOS_A, 150); shot(f, '05_mos_eisley_a')
        note('arrive Mos Eisley A (FR)', ok, area=area(f), pos=pos(f) if ok else None)
        if ok and os.environ.get('VISIT_C'):
            f.write_u32(NEXT_LEVEL, 22); okc = wait_area(f, 22, 110)
            ap = f.read_u32(0x24c164 + 22 * 0x80); apath = f.read(ap, 40).split(bytes(1))[0].decode('latin-1')
            for k in range(4): f.wait_frames(300); shot(f, '055_area_c_%d' % k)
            note('visit area C (FR copy)', okc and area(f) == 22 and 'MosEisley_FR' in apath, area=area(f), path=apath)
        if not ok: raise SystemExit

        f.write_u32(NEXT_LEVEL, MOS_D)                                     # game's own next-area global (warp.py)
        ok = wait_area(f, MOS_D, 150); shot(f, '06_mos_eisley_d')
        note('warp to Mos Eisley D (FR copy)', ok, area=area(f), pos=pos(f) if ok else None)
        if ok and os.environ.get('STUDTEST'):
            cp = f.read_u32(f.player() + 0x744); f.write_u32(cp, 1234); note('P1 level studs set', f.read_u32(cp) == 1234, counter=f.read_u32(cp))
        if not ok: raise SystemExit

        fin = splines.find(os.path.join(ROOT, 'work/diner/build/fr2/levels/episode_iv/moseisley_fr/moseisley_d/moseisley_d.psc'), 'door_finish_in')
        cx = sum(p[0] for p in fin[:4]) / 4; cz = sum(p[2] for p in fin[:4]) / 4; y = min(p[1] for p in fin[:4]) + 0.05
        ax = sum(p[0] for p in fin[4:]) / 4; az = sum(p[2] for p in fin[4:]) / 4      # door's other side
        bx, bz = 2 * cx - ax, 2 * cz - az                                            # mirrored: inside the Falcon
        f.teleport(bx, y, bz, hold=0.5); f.wait_frames(60); shot(f, '07_falcon_inside')
        note('teleport inside Falcon', area(f) == MOS_D, pos=pos(f))
        if os.environ.get('CTOR_BP'):
            nl = walk_toward(f, (bx, y, bz), (ax, y, az), DINER)
            f.pausing = True; BPA = 0x1b45e8 + 0x08804000; f.call("cpu.breakpoint.add", address=BPA, enabled=True)
            names = []; t = time.time()
            while time.time() - t < 60 and len(names) < 60:
                st = f.call("cpu.status")
                if st.get("stepping"):
                    a3 = f.call("cpu.getReg", name="a3")["uintValue"]; a1 = f.call("cpu.getReg", name="a1")["uintValue"]
                    nm = f.read(a3, 24).split(bytes(1))[0].decode('latin-1', 'replace') if 0x08800000 <= a3 < 0x0a000000 else hex(a3)
                    names.append((nm, hex(a1), area(f))); f.call("cpu.resume")
                time.sleep(0.02)
            f.call("cpu.breakpoint.remove", address=BPA); f.pausing = False
            note('creature ctor calls', True, calls=names); raise SystemExit
        nl = walk_toward(f, (bx, y, bz), (ax, y, az), DINER)
        note('walk across door_finish_in', nl in (25, DINER), next_level=nl, pos=pos(f))
        for k in range(3):
            f.wait_frames(60); shot(f, '075_after_door_%d' % k)
        ok = wait_area(f, DINER, 240)
        for i in range(5): shot(f, '08_diner_%d' % i); f.wait_frames(int(os.environ.get('DINER_STAY_FRAMES', '120')))
        note('arrive Dexter\'s Diner (area 59)', ok, area=area(f), pos=pos(f) if ok else None)
        tot1 = [f.read_u32(0x383880), f.read_u32(0x383884)]; cp = f.read_u32(f.player() + 0x744)
        note('studs in Diner (Cantina-style running total)', (not os.environ.get('STUDTEST')) or (cp and f.read_u32(cp) == 1234), p1_counter=f.read_u32(cp) if cp else None, unused_383880=tot1)
        if ok:
            raw = f.read(f.va(0x388150), 0xc0); ids = []
            for k in range(0, 0xc0, 4):
                v = struct.unpack_from('<H', raw, k)[0]
                if v == 0xffff: break
                ids.append(v)
            note('Diner residents list', 240 in ids and 241 in ids, residents=ids)
            if os.environ.get('DEXCHK'):
                cs = f.read_u32(0x25bec8); n = f.read_u32(cs); slots = f.read_u32(cs + 0x1c); names = f.read_u32(cs + 0x20)
                sl = {i: struct.unpack('<H', f.read(slots + i * 2, 2))[0] for i in (16, 18, 202, 240, 241)}
                nm = {i: f.read(names + i * 0x48 + 0xc, 24).split(bytes(1))[0].decode('latin-1', 'replace') for i in (0, 239, 240, 241)}
                note('char system', n == 242, charsys=hex(cs), count=n, slots={k: hex(v) for k, v in sl.items()}, names=nm, names_table=hex(names), slots_table=hex(slots))
            for k, (x, z) in enumerate(((-5.6, 2.6), (-6.6, 0.2), (-5.0, 1.2))):
                f.teleport(x, 0.05, z, hold=0.4); f.wait_frames(60); shot(f, '09_diner_tp_%d' % k)
    except (HarnessError, SystemExit) as e:
        if not isinstance(e, SystemExit): note('harness error', False, err=str(e))
        try: shot(f, 'zz_last')
        except Exception: pass
    finally:
        try:
            if f.fast_on: f.fast(False)
        except Exception: pass
        f.kill()
        json.dump(log, open(os.path.join(out, 'route_log.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
