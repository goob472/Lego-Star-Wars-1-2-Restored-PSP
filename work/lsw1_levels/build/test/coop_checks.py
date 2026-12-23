"""Co-op checks (both clients already launched by tools/harness/coop.py launch): connect, then
A) bounty table: both characters at the pad on both consoles -> the BH menu must open on BOTH,
B) Dexter's Diner (area 59) in co-op, C) Negotiations_A (area 199) in co-op: both arrive, session healthy.
Window captures of both consoles for each step into OUT. usage: coop_checks.py OUT"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
ps = [Fast.attach(45001), Fast.attach(45002)]; p1, p2 = ps; T0 = time.time(); R = {}
CUR_AREA, NEXT = 0x25c4a0, 0x25c420
def log(*a): print("[%6.1fs]" % (time.time() - T0), *a, flush=True)
def area(f):
    p = f.read_u32(CUR_AREA); return f.read_u32(p + 0x11c) if 0x08800000 <= p < 0x0c000000 else -1
def net(): return [dict(state=f.read_u32(0x3ace18), want=f.read_u32(0x3ace1c), err=f.read_u32(0x3ace4c), active=f.read_u32(0x3ace34), menu=f.menu_depth(), flag=f.flag(), area=area(f)) for f in ps]
def poss(f):
    b = f.read_u32(0x25c558)
    return [tuple(round(f.read_f32(b + i * 0xf68 + o), 2) for o in (0x6c, 0x70, 0x74)) for i in range(2)] if b else None
def shot(tag):
    for i, f in enumerate(ps):
        try: f.shot(os.path.join(OUT, "%s_p%d.png" % (tag, i + 1)), method="window", width=960)
        except Exception as e: log("shot err", tag, i + 1, str(e)[:80])
def until(pred, secs, what):
    t = time.time()
    while time.time() - t < secs:
        try:
            if pred(): log("ok:", what, "%.1fs" % (time.time() - t)); return True
        except Exception as e: log("exc in", what, str(e)[:100]); return False
        time.sleep(0.3)
    log("TIMEOUT:", what, net()); return False
def healthy(): n = net(); return all(x['err'] == 0 and x['want'] != 5 and x['active'] == 1 for x in n)
for f in ps:
    for _ in range(40):
        if f.player(): break
        f.press("cross", 6); f.wait_frames(60)
time.sleep(5)
def lobby(f):
    f.press("start", 6); f.wait_frames(30)
    for _ in range(3): f.press("down", 6); f.wait_frames(8)
    f.press("cross", 6); f.wait_frames(90)
lobby(p1); until(lambda: p1.read_u32(0x3ace18) == 2, 30, "P1 has the list")      # the network takes a while to join: before the list, X does nothing
p1.press("cross", 6); until(lambda: p1.read_u32(0x3ace18) == 1, 15, "P1 hosts")
lobby(p2); until(lambda: p2.read_u32(0x3ace18) == 2 and p2.read_u32(0x3acdf8 + 0x82c) > 0, 40, "P2 finds the game"); p2.press("down", 6); p2.wait_frames(10); p2.press("cross", 6)
R['connect'] = until(lambda: p1.read_u32(0x3ace18) == 3 and p2.read_u32(0x3ace18) == 4 and p1.menu_depth() == 0 and p2.menu_depth() == 0, 60, "co-op connected")
time.sleep(8); p1.press("start"); time.sleep(3)
if p1.menu_depth() > 0: p1.press("cross"); time.sleep(2)
log("dropped in", net(), "pos", poss(p1), poss(p2)); shot("0_dropin")
import hashlib
def blocks(f): return hashlib.md5(f.read(0x36e880, 0x408)).hexdigest()[:10], hashlib.md5(f.read(0x381f60, 0x210)).hexdigest()[:10]
s1, s2 = p1.read(0x36e880, 0x408), p2.read(0x36e880, 0x408); d = [i for i in range(0x408) if s1[i] != s2[i]]
u1, u2 = p1.read(0x381f60, 0x210), p2.read(0x381f60, 0x210)
# what 0xff7a0 (character unlocked) reads: SAVE+0x1a4.. (12-byte level records) and the 0x381f60 block
R['unlock_data_equal'] = s1[0x1a4:0x328] == s2[0x1a4:0x328] and u1 == u2
log("unlock data equal on host and client:", R['unlock_data_equal'], "| SAVE bytes that differ at all:", [hex(x) for x in d[:12]], len(d))
import json
FRAME_FN, FRAME_CTR, B_ = 0x128c7c, 0x25c0e4, 0x08804000
def _wait_step(f, secs=4.0):
    f.ws.settimeout(0.3); t = time.time(); hit = False
    while time.time() - t < secs:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') == 'cpu.stepping': hit = True; break
    f.ws.settimeout(10); return hit
def synced(fn, what):
    """Stop both emulators at the start of the same game frame (breakpoint on the per-frame update, frame counter
    lined up by letting the one behind run on), apply fn to both, resume: memory changes that keep lockstep."""
    for f in ps: f.pausing = True; f.call('cpu.breakpoint.add', address=B_ + FRAME_FN, enabled=True, log=False)
    st_ = [_wait_step(f) for f in ps]; ok, any_stop = all(st_), any(st_); c = [f.read_u32(FRAME_CTR) for f in ps]; n = 0
    while ok and c[0] != c[1] and n < 40:
        k = 0 if c[0] < c[1] else 1
        ps[k]._send('cpu.resume', {})
        if not _wait_step(ps[k]):                       # it waits for the other one's input: let that one run a frame too
            ps[1 - k]._send('cpu.resume', {}); _wait_step(ps[1 - k]); _wait_step(ps[k])
        c = [f.read_u32(FRAME_CTR) for f in ps]; n += 1
    aligned = (ok or any_stop) and c[0] == c[1]
    if aligned: fn()
    for f in ps: f.call('cpu.breakpoint.remove', address=B_ + FRAME_FN)
    for f in ps: f._send('cpu.resume', {}); f.pausing = False
    log("synced write (%s): aligned %s frames %s after %d steps" % (what, aligned, c, n)); return aligned
def paused(fn, what):
    return synced(fn, what)
def paused_old(fn, what):
    """Run fn while the co-op game is paused (both simulations stand on the same frame), then resume."""
    p1.press("start"); ok = until(lambda: p1.menu_depth() > 0 and p2.menu_depth() > 0, 10, "paused on both (%s)" % what)
    time.sleep(0.5); fn(); time.sleep(0.5)
    p1.press("cross"); until(lambda: p1.menu_depth() == 0 and p2.menu_depth() == 0, 10, "resumed on both")
    return ok
# ---- A: bounty table (both characters onto the pad, written on both consoles while paused)
def tele():
    for f in ps:
        b = f.read_u32(0x25c558)
        for i, (x, z) in enumerate(((23.2, -20.6), (23.701, -20.829))):
            c = b + i * 0xf68; blk = bytearray(f.read(c + 0x6c, 0x48))
            for off in (0x6c, 0x90, 0x9c, 0xa8): blk[off - 0x6c:off - 0x6c + 12] = struct.pack("<3f", x, 0.211, z)
            f.write(c + 0x6c, bytes(blk))
paused(tele, "teleport"); time.sleep(1.0)
log("after teleport pos", poss(p1), poss(p2), "match", poss(p1) == poss(p2))
opened = until(lambda: p1.menu_depth() > 0 or p2.menu_depth() > 0, 15, "BH menu on a console")
time.sleep(1.5); n = net(); log("menu state", n); shot("A_bounty_table")
R['bh_menu'] = [x['menu'] for x in n]; R['bh_menu_same_on_both'] = (n[0]['menu'] > 0) == (n[1]['menu'] > 0)
for f in ps:
    if f.menu_depth() > 0: f.press("circle"); time.sleep(1.0)
until(lambda: p1.menu_depth() == 0 and p2.menu_depth() == 0, 10, "menu closed on both")
R['healthy_after_A'] = healthy(); log("health", net())
exec(compile(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'coop_route_part.py')).read(), 'coop_route_part.py', 'exec'))
