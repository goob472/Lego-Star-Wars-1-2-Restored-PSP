"""Status screen of LSW1 level LEVEL in story mode, reached by warping level -> status area.
 LEVEL 32: the hint line ("new story completion" case). LEVEL 50/51/52: "Continue Story" alone -> ending -> credits -> Diner.
usage: check_ending.py LEVEL [fast] [skip]   (fast: each ending cut is finished by hand; skip: Start is pressed 5 s into the credits, which have to end
 within 8 s then, long before their own end, and go to the Diner all the same, #130). Memory + window captures; seconds are the game's.
 PASS (50/51/52): status screen, every area of the ending, credits, Diner, in this order. Without skip the credits run to their own end. The question where to
 save (asked when no slot was chosen) is patched out and not tested."""
import os, sys, math, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap, emuclock as time
lt = C.lt; L = int(sys.argv[1]); D = os.environ.get('SHOTDIR', '.')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
lv = next(l for l in C.man['levels'] if l['id'] == L); STATUS = lv['status_area']; f = C.start(); u = lambda n: f.read_u32(S[n]); s32 = lambda v: v - (1 << 32) if v >> 31 else v
if os.environ.get('PPSSPP_GRAPHICS') == 'null': wincap.grab = lambda *a: False          # no picture to capture
def say(*a): print('[%s]' % time.strftime('%H:%M:%S'), *a, flush=True)
f.write_u32(0x14a798, 0)                            # the status screen does not ask where to save (menu 0x3e8, no slot was chosen): its save menus are not what is tested
def loaded(a, secs=150):
    t0 = time.time()
    while time.time() - t0 < secs:
        if lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: return True
        time.sleep(0.3)
    return False
def control():
    """waits until the stick moves player 1: a warp out of the opening scene, which no player can do, was seen to leave the Diner without players later"""
    at = lambda: struct.unpack('<3f', f.read(f.player() + 0x6c, 12)) if f.player() > 0x08800000 else (0, 0, 0)
    for k in range(120):
        a = at(); f.stick(1, 0); f.wait_frames(15); f.stick(0, 0); f.wait_frames(15); b = at()
        if a != (0, 0, 0) != b and .05 < math.dist(a, b) < 3: return True
        if k % 4 == 3: f.press('start'); f.wait_frames(10)
    return False
first = lv['areas'][0]
if len(sys.argv) > 2 and sys.argv[2].isdigit(): first = int(sys.argv[2])          # a playable area of the level
say('level', L, 'first area', first); f.write_u32(lt.NEXT_LEVEL, first); say('loaded', loaded(first), lt.area(f)); time.sleep(8)
say('player 1 can move', control(), lt.area(f)); say('party', hex(f.player()), 'area flags', hex(f.read_u32(f.read_u32(0x25c4a0) + 0x12c)))
if L == 32: f.write(S['lsw1_save_levels'] + 1, bytes(1))
say('free play flag', f.read_u32(0x25c330), 'from_diner', s32(u('from_diner')))
for k in range(6):
    f.write_u32(lt.NEXT_LEVEL, STATUS); there = loaded(STATUS, 25)
    if there: break
say('status loaded', there)
t0 = time.time(); seen = None; shot = 0; left = False; n0 = u('lsw1_sm_hint_draws')
while time.time() - t0 < 150:
    v = dict(end=s32(u('lsw1_sm_end_level')), endnext=s32(u('lsw1_sm_end_next')), two=f.read(0x253b26, 1)[0], new=f.read(0x253b30, 1)[0], hint=u('lsw1_sm_hint'),
             draws=u('lsw1_sm_hint_draws') - n0, alpha=hex(u('lsw1_sm_hint_alpha')), t55ok=f.read_u32(0x36f044) == f.read_u32(0x36ff78), next=hex(f.read_u32(lt.NEXT_LEVEL)), area=lt.area(f))
    k = {a: b for a, b in v.items() if a != 'draws'}
    if k != seen: say(v); seen = k
    if v['area'] != STATUS or v['next'] != '0xffffffff': left = True; break
    el = time.time() - t0
    if el > 10 * (shot + 1) and shot < 6: wincap.grab(os.path.join(D, 'st%d_%d.png' % (L, shot)), 0.5); shot += 1
    if L == 32 and (v['draws'] > 60 or el > 110): break
    if L != 32 and el > 45: f.press('cross')
    time.sleep(0.4 if L == 32 else 0.1)
if L == 32: wincap.grab(os.path.join(D, 'st32_hint.png'), 0.6); say('RESULT hint draws', v['draws'], 'alpha', v['alpha'], 'PASS' if v['draws'] > 0 and v['hint'] == 1 else 'FAIL')
else:
    want = [STATUS] + next(l['areas'] for l in C.man['levels'] if l['id'] == lv['next_level']) + [195, 59]
    path = [(STATUS, '', 0)] if there else []; t0 = time.time(); cuts = None; skip = None; timer = lambda: struct.unpack('<f', f.read(0x25dfac, 4))[0]
    while time.time() - t0 < 900:
        a, nx = lt.area(f), f.read_u32(lt.NEXT_LEVEL)
        if not path or path[-1][:2] != (a, hex(nx)): path.append((a, hex(nx), round(time.time() - t0))); say('area', a, 'next', hex(nx), 'level', s32(f.read_u32(0x25c444)), 'credits_on', u('lsw1_credits_on'), 'loads', u('lsw1_credits_loads'), 'track', f.read(0x254b80, 2).hex()); at = time.time()
        if nx == 0xffffffff and 293 <= a <= 298 and 'fast' in sys.argv and time.time() - at > 12:
            c = C.cut_names(f)
            if c != cuts: say('cuts', c); cuts = c
            for nm in c: nm = nm[0] if isinstance(nm, (tuple, list)) else nm; say(C.cut_finished(f, nm))
            time.sleep(4)
        if a == 195 and nx == 0xffffffff and 'skip' in sys.argv:
            if skip is None and timer() >= 5: 
                n = u('lsw1_credits_skipped'); at0 = timer(); f.press('start', 6); t1 = time.time(); end = None
                while end is None and time.time() - t1 < 8:
                    if lt.area(f) != 195 or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: end = round(time.time() - t1, 1)
                    else: time.sleep(0.05)
                limit = struct.unpack('<f', f.read(0x25cc20, 4))[0]
                skip = u('lsw1_credits_skipped') - n == 1 and end is not None and at0 + 20 < limit; say('Start at', round(at0, 1), 'of', limit, 's: the credits ended after', end, 's; taken', u('lsw1_credits_skipped') - n)
        elif a == 195 and nx == 0xffffffff and time.time() - at > 14:
            k = int((time.time() - at) // 12)
            if k <= 5 and not os.path.exists(os.path.join(D, 'cred%d_%d.png' % (L, k))): wincap.grab(os.path.join(D, 'cred%d_%d.png' % (L, k)), 0.4); say('credits', k, 'timer', struct.unpack('<f', f.read(0x25dfac, 4))[0], 'limit', struct.unpack('<f', f.read(0x25cc20, 4))[0])
        if a == 59 and nx == 0xffffffff: break
        time.sleep(0.1)
    t1 = time.time()
    for k in range(150):
        pl = [f.read_u32(0x2498dc + 4 * i) for i in range(2)]
        if k % 10 == 0 or pl[0]: say('diner', round(time.time() - t1), 's, players', [hex(x) for x in pl], 'hearts', f.read(pl[0] + 0xf35, 1)[0] if pl[0] > 0x08800000 else None, 'cuts', C.cut_names(f), 'area', lt.area(f), 'credits_on', u('lsw1_credits_on'))
        if pl[0] > 0x08800000: break
        time.sleep(2)
    way = [p[0] for i, p in enumerate(path) if (i == 0 or path[i - 1][0] != p[0]) and 0 < p[0] < 0xffffffff and p[0] != 176]        # (between two areas; 176: the Cantina, which the Diner stands in for)
    say('RESULT', 'PASS' if lt.area(f) == 59 and f.player() > 0x08800000 and u('lsw1_credits_loads') > 0 and ('skip' not in sys.argv or skip) and way == want else 'FAIL', 'path', way, 'expected', want, 'player', hex(f.player()))
__import__('killmine').killmine()
