"""Issue #129: L1Maul_B (area 305): Darth Maul stops at locator MAUL6 and never jumps to MAUL7. PASS/FAIL from memory.

Player 1 starts the chase (trigger area Wait_Start) and catches up with Maul at each of his waits; he runs his own script.
1. he goes through his states in order, every RunAway of them (a wait can be too short to be read);
2. he waits at the locators the script names, checked from MAUL5 on (his nearest point as he arrives, waits or sets
   off again, within 0.35), MAUL7 and MAUL8 after a big jump (+0xd7d = 0x20);
3. he ends the chase at MAUL10, the way to the next area;
4. the jump to MAUL7 starts at MAUL6 (+0xb50 = where a big jump under way began), whose floor is 0.105 above the locator;
5. LSW1's distance was used: a walk ended 0.1 or more from its locator (l1ar_count > 0; not counted in the control).
Player 1 stays at the start while Maul runs: Maul is then far from the camera, where the PSP moves him in full only every few frames.
usage: python check_maul_129.py [control]     control: l1ar_off = 1, the PSP's test alone: he stops in RunAway4 at MAUL6
"""
import math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
from fast import TICKS_PER_FRAME
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA, MAUL = 305, 56
CONTROL = 'control' in sys.argv[1:]
START = (1.19, 0.1, 0.06)                                 # in the trigger area Wait_Start
ENDS = {'Wait4': ('MAUL7', (8.61, 2.73, 2.35)), 'Wait5': ('MAUL8', (8.26, 2.73, 5.73)), 'Wait6': ('MAUL9', (5.6, 2.72, 7.14)),
        'Wait3': ('MAUL5', (5.01, 1.37, 0.31))}
MAUL6, MAUL10 = (5.97, 1.95, 0.32), (5.44, 2.70, 13.49)
ORDER = ['Base', 'RunAway1', 'Wait1', 'RunAway2', 'Wait2', 'RunAway3', 'Wait3', 'RunAway4', 'Wait4', 'RunAway5', 'Wait5',
         'RunAway6', 'Wait6', 'RunAway7']
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32; V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))
    f.write_u32(G(S['l1ar_off']), int(CONTROL))
    lv = next(l for l in C.man['levels'] if AREA in l['areas'])
    f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
    for k in range(900):
        if lt.area(f) == AREA and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(100)
    base = U(C.CHARS)
    maul = next(c for c in (base + i * C.CSTRIDE for i in range(min(U(C.NCHARS), 64)))
                if U(c + 0x20c) & 1 and struct.unpack('<h', f.read(c + 0xf22, 2))[0] == MAUL)

    def state():
        s = U(maul + 0x2c0)
        return C.cstr(f, U(s + 0x18), 24) if 0x08800000 < s < 0x0c000000 else None

    now = lambda: f.ticks() / TICKS_PER_FRAME            # emulated frames
    seen, ends, jumps, since, n0 = [], {}, {}, now(), U(G(S['l1ar_count'])); start7 = None; near = {}
    while len(seen) < 40:
        s = state(); q = V(maul + 0x6c)
        if not seen or s != seen[-1]:
            seen.append(s); since = now(); ends[s] = q
            print('  %-9s at %s' % (s, [round(x, 2) for x in q]), flush=True)
        n = int(s[-1]) if (s or '')[-1:].isdigit() else 0            # a wait can be too short to be read: the runs before and after count too
        for w in {'Wait%d' % n, 'Wait%d' % (n - 1) if (s or '').startswith('RunAway') else ''} & set(ENDS):
            near[w] = min(near.get(w, 99), math.dist(q, ENDS[w][1]))
        if f.read(maul + 0xd7d, 1)[0] == 0x20:
            if s == 'RunAway4' and not start7: start7 = V(maul + 0xb50)
            jumps[s] = True
        if s == 'Base' or (s or '').startswith('RunAway'): C.safe(f); f.teleport(*START, hold=0.05)      # out of his way
        elif (s or '').startswith('Wait'): C.safe(f); f.teleport(q[0] + 0.35, q[1] + 0.15, q[2] + 0.2, hold=0.05)
        if s == 'RunAway7' and math.dist(q, MAUL10) < 0.35 or now() - since > 900: break
        f.wait_frames(4)
    end = V(maul + 0x6c); n1 = U(G(S['l1ar_count']))
    left = iter(ORDER)
    check('Maul goes through his chase in order', all(s in left for s in seen) and all('RunAway%d' % k in seen for k in range(1, 8)), last=seen[-1])
    check('his jump to MAUL7 starts at MAUL6', start7 and math.dist(start7, MAUL6) < 0.35, start=start7 and [round(x, 2) for x in start7])
    for s, (loc, at) in sorted(ENDS.items()):
        d = near.get(s)
        check('he waits at %s (%s)' % (loc, s), d is not None and d < 0.35, distance=d and round(d, 2))
    check('he jumps to MAUL7', jumps.get('RunAway4', False)); check('he jumps to MAUL8', jumps.get('RunAway5', False))
    check('he ends the chase at MAUL10', math.dist(end, MAUL10) < 0.35, at=[round(x, 2) for x in end])
    check("a walk ended by LSW1's distance", n1 > n0, count=n1 - n0)
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS' if res and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res)), '(control)' if CONTROL else '')
sys.exit(0 if res and all(res) else 1)
