"""Issue #70: a destroyed Diner guest breaks apart into flying pieces, as in LSW1 (it used to vanish).

The break-apart (BOOT 0x136834, called on the lethal blow from 0x13853c) spawns one piece (0xb5610, called at 0x137120)
per per-bone geometry object of the character's visible parts (part table entry +4, one slot per bone), as TT's own
PSP characters have them (LSW2 battledroid: every piece; hansolo: head, hands, hair beside the skinned body).
The Diner's guests are LSW1's playable characters with LSW1's own models (the 55 "L1" copies converted by ghg2phg),
and ghg2phg used to merge LSW1's rigid per-bone meshes into each part's skinned geometry: no per-bone geometry, no
pieces, and the guest (a spawned character) was removed in the same frame. Now the rigid meshes stay per-bone
(VTYPE 0x122, bone space).
Steps: new game in the Cantina, every character unlocked (the crowd only uses unlocked ones), the Diner through the
pause menu; guests that do not deflect (type flag 8: Jedi, Padme) are hit with the test hit (lsw1_test_hit, kind 0x4c)
with one health left until the break-apart runs for them, with breakpoints on it and on the piece spawn call. A guest can also leave
without dying (a room change removes and refills every guest): it is skipped.
PASS: at least 3 guests destroyed, each spawning at least one piece.
(The piece count is a lower bound: repeated stops at one breakpoint are not all seen; one is enough here.)
usage: python diner_breakapart.py"""
import os, sys, json
import time as rt
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'diner_info.py'), encoding='utf-8').read(); exec(src[:src.index("def obs():")])
B, CHARS, NCHARS, STRIDE = 0x08804000, 0x25c558, 0x25de9c, 0xf68
BREAK, SPAWN = 0x136834, 0x137120   # the break-apart (a0 = the character); its jal 0xb5610 (one piece), s2 = the character
res = []


def check(name, ok, **kw):
    res.append(bool(ok)); print('%-50s %s %s' % (name, 'ok' if ok else 'WRONG', kw), flush=True)


def s16(a): return int.from_bytes(f.read(a, 2), 'little', signed=True)
def chars():
    base, n = f.read_u32(CHARS), f.read_u32(NCHARS)
    return [base + i * STRIDE for i in range(min(n, 64)) if base and f.read_u32(base + i * STRIDE + 0x20c) & 1]
def players(): return [p for p in (f.read_u32(0x2498dc + 4 * k) for k in range(8)) if p]
def cid(c): return s16(c + 0xf22)
def hp(c): return f.read(c + 0xf35, 1)[0]
def name(i):
    p = f.read_u32(S['lsw1_chars_table'] + i * 0x48 + 0xc)
    n = C.cstr(f, p, 32).lower() if 0x08800000 < p < 0x0c000000 else ''
    return n[2:] if n.startswith('l1') else n
def deflects(c): return f.read_u32(f.read_u32(c + 0x64) + 4) & 8 != 0      # type flag 8 (Jedi, Padme): blocks the test hit
def is_guest(c): return cid(c) not in (240, 241) and f.read(c + 0x290, 1)[0] == 0xff and c not in players()


def kill(c, p1):
    """Test hits until c is destroyed; returns (pieces spawned for c, destroyed = the break-apart ran for c). A guest can
    also leave without dying: a room change (lsw1_crowd room_change, LSW1 0x24e820) removes and refills every guest."""
    pieces = 0; broke = False; id_ = cid(c); f.pausing = True
    for a in (BREAK, SPAWN): f.call('cpu.breakpoint.add', address=B + a, enabled=True)
    rt.sleep(0.3)
    for blow in range(3):
        if c not in chars() or cid(c) != id_ or hp(c) == 0 or broke: break
        f.write(c + 0xf35, b'\x01')        # one health left: this blow is the lethal one (the damage path is not tested here)
        f.write_u32(S['lsw1_test_hit_by'], p1); f.write_u32(S['lsw1_test_hit'], c)
        t0 = rt.time()
        while rt.time() - t0 < 2.5:
            # a stop event can be lost while a write is answered: poll the CPU state instead of waiting for the event
            if not f.call('cpu.status').get('stepping'):
                f.ws.settimeout(0.05)
                try: f.ws.recv()
                except Exception: pass
                continue
            r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
            pc = f.call('cpu.status').get('pc', 0) - B
            if pc == BREAK and g['a0'] == c: broke = True
            if pc == SPAWN and g['s2'] == c: pieces += 1
            f._send('cpu.resume', {})
    for a in (BREAK, SPAWN): f.call('cpu.breakpoint.remove', address=B + a)
    for k in range(20):         # a hit can still be queued from the last resume: let the CPU run before leaving pause mode
        try:
            while True: f.ws.recv()
        except Exception: pass
        if not f.call('cpu.status').get('stepping'): break
        f._send('cpu.resume', {}); rt.sleep(0.2)
    f.ws.settimeout(10); f.pausing = False
    return pieces, broke


try:
    for k in range(8): f.write_u32(S['lsw1_save_unl'] + 4 * k, 0xffffffff)
    enter()
    check('in the Diner', lt.area(f) == 59, area=lt.area(f))
    f.write_u32(S['lsw1_test_hit_kind'], 0x4c); p1 = f.read_u32(0x2498dc)
    f.wait_frames(600)          # the crowd's first fill (room_change) is over before guests are picked
    done, seen = [], set(); t0 = rt.time()
    while rt.time() - t0 < 150 and len(done) < 4:
        g = [c for c in chars() if is_guest(c) and c not in seen and not deflects(c)]
        if not g: f.wait_frames(60); continue
        c = g[0]; seen.add(c); nm = name(cid(c))
        pieces, gone = kill(c, p1)
        print('  %-16s id %d pieces %d destroyed %s' % (nm, cid(c), pieces, gone), flush=True)
        if gone: done.append((nm, pieces))
        f.wait_frames(30)
    check('guests destroyed', len(done) >= 3, destroyed=done)
    check('each broke apart into pieces', done and all(p > 0 for _, p in done), pieces=[p for _, p in done])
except Exception as e:
    print('EXC', repr(e)[:300]); res.append(False)
finally:
    __import__('killmine').killmine()
print('RESULT: %s (%d of %d checks)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))
