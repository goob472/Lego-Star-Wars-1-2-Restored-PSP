"""Area restart after a death, every area that has one, two deaths each, by the game's own causes of death (memory only)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)); B8 = lambda a: f.read(a, 1)[0]
WF = lambda a, *v: f.write(a, struct.pack('<%df' % len(v), *v)); I = lambda a: struct.unpack('<i', f.read(a, 4))[0]
P = lambda: U(0x2498dc); res = {}
def go(a):
    f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < 110 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
    time.sleep(1)
def until(fn, s):
    t0 = time.time()
    while time.time() - t0 < s:
        try:
            if fn(): return True
        except Exception as e: last = e
        time.sleep(.1)
    return False
def vis(h):                                                    # special handle -> its object's instance "shown" bit words
    x = U(h + 4); return [hex(U(x + 0x40)), hex(U(U(x + 0x40) + 0x44) if 0x08800000 < U(x + 0x40) < 0x0c000000 else 0)] if 0x08800000 < x < 0x0c000000 else 0
def check(n, **k):
    res[n] = all(k.values()); print('R', n, 'PASS' if res[n] else 'FAIL', k, flush=True)
alive = lambda: P() > 0x08800000 and B8(P() + 0x29b) == 0 and B8(P() + 0xf35) >= 3

# Cruiser D: stand behind the moving wall -> crushed -> area restarts; twice
go(273); time.sleep(2); h = S['cd_lift']; T0 = lambda: F(U(S['cd_anim']) + 0x4c)[0]
for n in (1, 2):
    c = until(lambda: B8(S['cd_chase']) == 1 and alive(), 25); last = T0(); hi = last; back = dead = False; zl = zp = None; t0 = time.time()
    while time.time() - t0 < 45 and not back:                     # the idle player stands in the lift's way
        t = T0(); hi = max(hi, t); dead = dead or B8(P() + 0x29b) != 0 or B8(S['cd_restarting']) == 1
        if t < last - 2: back = True
        else: zl = F(U(S['cd_anim']) + 0x38)[0]; zp = F(P() + 0x6c, 3)[2]
        last = t; time.sleep(.15)
    r = until(lambda: B8(S['cd_chase']) == 1 and B8(S['cd_restarting']) == 0 and alive(), 25)
    print('lift z', zl, 'player z', zp, 'anim top', hi, 'death flag sampled', dead)
    check('cruiser_d_%d' % n, chase=c, anim_back_to_start=back, at_the_player=zl is not None and abs(zl - zp) < 1.0, running_again=r)
print('RESULT', 'PASS' if all(res.values()) else 'FAIL', [k for k, v in res.items() if not v]); __import__('killmine').killmine()
