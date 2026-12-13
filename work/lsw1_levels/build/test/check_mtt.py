"""Invasion of Naboo (Gungan_A, area 205): the MTT chain "mtt_chain" (#33). PASS/FAIL.

LSW1 data (gungan_a.txt, chain=2,S = PSP chain 1, step S-1):
  step 0 mtt_chain: the MTT crashes in (trigger_sock 0,1.7);
  steps 1-3 mtt_engine_3a / 3b / 3c: three Force holds on the engine (type 5);
  step 4 mtt_engine_3d (type 26: the Force chooser blows it up without the button);
  step 5 the explosion (auto_start); level.scp opens the to_mtt nav links once ObstacleChainPhase > 5;
  step 6 mtt_exp_4a / mtt_exp_9 / mtt_exp_11a, step 7 mtt_exp_9a: wreck pieces of type 25, blown up by hits
  (LSW1 0x2b5df0), 250 studs each; obstacle "well" has mtt_exp_9a as its trigger.
Steps 4, 6 and 7 have no animation of their own: lsw1_puzzles.c l1p_blowsteps_frame plays them once their objects are
blown up (gen_blowsteps.py rows).
The check: crash the MTT in, hold the Force round the engine until the explosion (phase 6 and step 5 done), then attack
4a and 11a (phase 7) and 9a (the well plays).
Enemies are moved out of play (test assist, as check_doortrig DT_CLEAR) so the Force holds and hits are not interrupted.
Checks: phase stays 6 after the explosion; 4a alone keeps 6, 11a moves it to 7; the code plays steps 4, 6 and 7
(l1p_bs_plays + 3); the well plays. env: MT_TRIES=n rounds of eight Force holds (default 3)."""
import os, sys, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, special_vis as SV
lt = C.lt
f = C.start()
f.write_u32(lt.NEXT_LEVEL, 205); print('reached', lt.wait_area(f, 205, 150, presses_max=0), flush=True); f.wait_frames(120)


def gizmos():
    a = f.read_u32(lt.CUR_AREA); arr = f.read_u32(a + 0x250); n = min(f.read_u32(a + 0x1cc), 500)
    return list(struct.unpack('<%dI' % n, f.read(arr, 4 * n)))


def chain(c=1):                                          # [(step, state)] of PSP chain c (gizmo +0x88 / +0x89, +0x24 state)
    out = []
    for g in gizmos():
        b = f.read(g, 0x90)
        if struct.unpack_from('<b', b, 0x88)[0] == c: out.append((struct.unpack_from('<b', b, 0x89)[0], struct.unpack_from('<I', b, 0x24)[0]))
    return [st for _, st in sorted(out)]


def phase(): return f.read(f.read_u32(lt.CUR_AREA) + 0x1d1, 1)[0]   # area +0x1d0 + chain: index of the current step


def recs():                                              # Force records (area +0x7f8, count +0x7fc, 200 bytes): name +8, flags +0x20
    ar = f.read_u32(lt.CUR_AREA); bp, bn = f.read_u32(ar + 0x7f8), f.read_u32(ar + 0x7fc)
    return {C.cstr(f, f.read_u32(bp + 200 * i + 8), 20): bp + 200 * i for i in range(min(bn, 200))}


def used(r): return f.read_u32(r + 0x20) & 0x101 != 0


f.teleport(4.0, 0.05, -1.0, hold=0.5); f.wait_frames(600)
f.teleport(-0.5, 0.05, -4.0, hold=0.5); f.wait_frames(600)
print('crashed in', chain(), flush=True)
base = f.read_u32(C.CHARS); k = 0
for i in range(min(f.read_u32(C.NCHARS), 64)):
    c = base + i * C.CSTRIDE
    if f.read_u32(c + 0x208) & 1:
        f.write_u32(c + 0x20c, f.read_u32(c + 0x20c) & ~1)
        for o in (0x6c, 0x90, 0x9c, 0xa8): f.write(c + o, struct.pack('<3f', 0.0, -500.0, 0.0))
        k += 1
print('enemies cleared', k, flush=True)

SYM = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
def plays(): return f.read_u32(SYM['l1p_bs_plays'])      # steps played by l1p_blowsteps_frame
NAMES = ('mtt_engine_3a', 'mtt_engine_3d', 'mtt_exp_4a', 'mtt_exp_11a', 'mtt_exp_9a')
R = recs(); SP = SV.specials(f); ok = True
if len(chain()) != 8 or any(n not in R or n not in SP for n in NAMES):
    print('data: chain', chain(), 'missing', [n for n in NAMES if n not in R or n not in SP]); ok = False
p0 = plays() if ok else 0
fp = SP['mtt_engine_3a'][1] if ok else None
for rnd in range(int(os.environ.get('MT_TRIES', '3')) if ok else 0):   # hold the Force from each side of the engine (it picks the nearest object)
    for d in (4, 3, 0, 5, 2, 6, 1, 7):
        a = d * math.pi / 4; ux, uz = math.cos(a), math.sin(a)
        SV.walk(f, (fp[0] + 1.4 * ux, fp[1] + 0.1, fp[2] + 1.4 * uz), (fp[0] + 0.6 * ux, fp[2] + 0.6 * uz), frames=48)
        f.hold('circle'); f.wait_frames(240); f.hold('circle', False); f.wait_frames(20)
        if phase() >= 6: break
    print('round', rnd, 'phase', phase(), 'chain', chain(), flush=True)
    if phase() >= 6: break
checks = {}
if ok:
    f.wait_frames(120)                                   # the wreck pieces wait for hits: the chain must stay at step 6
    ch = chain()
    checks['explosion'] = phase() == 6 and ch[:4] == [2, 2, 2, 2] and ch[5] == 2 and used(R['mtt_engine_3d']) and plays() - p0 == 1
    print('after the Force: phase', phase(), 'chain', ch, 'mtt_engine_3d used', used(R['mtt_engine_3d']), 'plays', plays() - p0, flush=True)
    for nm, want in (('mtt_exp_4a', 6), ('mtt_exp_11a', 7), ('mtt_exp_9a', 7)):   # attack each wreck piece from each side until it is blown up
        for d in (4, 0, 2, 6, 1, 3, 5, 7):
            if used(R[nm]): break
            p = SV.specials(f)[nm][1]; a = d * math.pi / 4; ux, uz = math.cos(a), math.sin(a)
            SV.walk(f, (p[0] + 1.2 * ux, p[1] + 0.1, p[2] + 1.2 * uz), (p[0] + 0.45 * ux, p[2] + 0.45 * uz), frames=40)
            for _ in range(12): f.hold('square', True); f.wait_frames(6); f.hold('square', False); f.wait_frames(6)
        f.wait_frames(60)
        checks[nm] = used(R[nm]) and phase() == want
        print('hit', nm, 'used', used(R[nm]), 'phase', phase(), '(want %d)' % want, 'plays', plays() - p0, flush=True)
    f.wait_frames(120)
    well = [f.read_u32(g + 0x24) for g in gizmos() if C.cstr(f, g, 16) == 'well']
    checks['last step played'] = plays() - p0 == 3
    checks['well'] = well == [2]                          # the engine's own trigger on mtt_exp_9a
    print('after the hits: phase', phase(), 'chain', chain(), 'well', well, 'plays', plays() - p0, flush=True)
ok = ok and len(checks) == 6 and all(checks.values())
__import__('killmine').killmine()
print('RESULT:', 'PASS' if ok else 'FAIL', checks, flush=True)
