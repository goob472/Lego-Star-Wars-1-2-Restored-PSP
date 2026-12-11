"""Status screen of LSW1 level LEVEL in story mode, reached by warping level -> status area.
 LEVEL 32: the hint line ("new story completion" case). LEVEL 29/30/31: "Continue Story" alone -> ending -> credits -> Diner.
usage: check_ending.py LEVEL [fast]   (fast: each ending cut is finished by hand). Memory + window captures."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; L = int(sys.argv[1]); D = os.environ.get('SHOTDIR', '.')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
STATUS = {32: 203, 29: 183, 30: 188, 31: 193}[L]; f = C.start(); u = lambda n: f.read_u32(S[n]); s32 = lambda v: v - (1 << 32) if v >> 31 else v
def say(*a): print('[%s]' % time.strftime('%H:%M:%S'), *a, flush=True)
def loaded(a, secs=150):
    t0 = time.time()
    while time.time() - t0 < secs:
        if lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: return True
        time.sleep(0.3)
    return False
first = struct.unpack('<h', f.read(f.read_u32(f.read_u32(0x25c4a0) and S['lsw1_level_table'] + L * 0x70), 2))[0]
if L < 32: f.write_u32(S['from_diner'], L)
if len(sys.argv) > 2 and sys.argv[2].isdigit(): first = int(sys.argv[2])          # a playable area of the level
say('level', L, 'first area', first); f.write_u32(lt.NEXT_LEVEL, first); say('loaded', loaded(first), lt.area(f)); time.sleep(8); say('party', hex(f.player()), 'area flags', hex(f.read_u32(f.read_u32(0x25c4a0) + 0x12c)))
if L == 32: f.write(S['lsw1_save_levels'] + 1, bytes(1))
say('free play flag', f.read_u32(0x25c330), 'from_diner', s32(u('from_diner')))
f.write_u32(lt.NEXT_LEVEL, STATUS); say('status loaded', loaded(STATUS))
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
    if L < 32 and el > 45: f.press('cross'); time.sleep(0.7)
    time.sleep(0.4)
if L == 32: wincap.grab(os.path.join(D, 'st32_hint.png'), 0.6); say('RESULT hint draws', v['draws'], 'alpha', v['alpha'], 'PASS' if v['draws'] > 0 and v['hint'] == 1 else 'FAIL')
else:
    path = []; t0 = time.time(); cuts = None
    while time.time() - t0 < 420:
        a, nx = lt.area(f), f.read_u32(lt.NEXT_LEVEL)
        if not path or path[-1][:2] != (a, hex(nx)): path.append((a, hex(nx), round(time.time() - t0))); say('area', a, 'next', hex(nx), 'level', s32(f.read_u32(0x25c444)), 'credits_on', u('lsw1_credits_on'), 'loads', u('lsw1_credits_loads'), 'track', f.read(0x254b80, 2).hex()); at = time.time()
        if nx == 0xffffffff and 293 <= a <= 298 and 'fast' in sys.argv and time.time() - at > 12:
            c = C.cut_names(f)
            if c != cuts: say('cuts', c); cuts = c
            for nm in c: nm = nm[0] if isinstance(nm, (tuple, list)) else nm; say(C.cut_finished(f, nm))
            time.sleep(4)
        if a == 195 and nx == 0xffffffff and time.time() - at > 14:
            k = int((time.time() - at) // 12)
            if k <= 5 and not os.path.exists(os.path.join(D, 'cred%d_%d.png' % (L, k))): wincap.grab(os.path.join(D, 'cred%d_%d.png' % (L, k)), 0.4); say('credits', k, 'timer', struct.unpack('<f', f.read(0x25dfac, 4))[0], 'limit', struct.unpack('<f', f.read(0x25cc20, 4))[0])
            if k > 1: f.press('triangle'); time.sleep(1)
        if a == 59 and nx == 0xffffffff: break
        time.sleep(0.4)
    for k in range(30):
        pl = [f.read_u32(0x2498dc + 4 * i) for i in range(2)]; say('diner', k * 2, 'players', [hex(x) for x in pl], 'hearts', f.read(pl[0] + 0xf35, 1)[0] if pl[0] > 0x08800000 else None, 'cuts', C.cut_names(f), 'area', lt.area(f), 'credits_on', u('lsw1_credits_on'))
        if pl[0] > 0x08800000: break
        time.sleep(2)
    say('RESULT', 'PASS' if lt.area(f) == 59 and f.player() > 0x08800000 and u('lsw1_credits_loads') > 0 else 'FAIL', 'path', [p[0] for p in path], 'player', hex(f.player()))
__import__('killmine').killmine()
