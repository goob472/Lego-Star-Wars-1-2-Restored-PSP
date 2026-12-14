"""#59: a hidden obstacle makes no sound. Negotiations_A's hanging lifts (chain 3 / 4 step 2, auto_start, sfx_animating
NegC_HangPlat, a loop) are hidden until their Force lift is built, but the PSP runs a hidden step's auto_start animation:
lsw1_obsfx.c played their loop from area start. Checks, for 10 s after area start, that no hidden obstacle has a sound
going in lsw1_obsfx.c's table (without the fix: the two lifts, state 1 going 1)."""
import os, sys, struct
T = os.getcwd(); sys.path.insert(0, os.path.join(T, '..', '..', 'tools')); sys.path.insert(0, T)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; B = 0x08804000
SYM = {}
for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')):
    p = l.split()
    if len(p) >= 2: SYM[p[1]] = int(p[0], 16)
aid = C.AREA['negotiations_a']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True); f.wait_frames(60)
bad = 0; hidden_anim = set()
for k in range(10):
    n = struct.unpack('<i', f.read(SYM['ntab'], 4))[0]; raw = f.read(SYM['tab'], 24 * n)
    for i in range(n):
        obs, o, o1, c, an, door, small, panel, state, going, live, _all = struct.unpack_from('<I4h7B', raw, 24 * i)
        if not live or not obs: continue
        hid = f.read(obs + 0x8b, 1)[0] & 1
        if hid and an >= 0: hidden_anim.add(i)
        if hid and (going or state): bad += 1; print('  hidden obstacle %d sounding: state %d going %d' % (i, state, going), flush=True)
    f.wait_frames(60)
print('hidden obstacles with a moving sound:', sorted(hidden_anim), flush=True)
__import__('killmine').killmine()
print('RESULT: %s' % ('PASS' if not bad and len(hidden_anim) >= 2 else 'FAIL'), flush=True)
