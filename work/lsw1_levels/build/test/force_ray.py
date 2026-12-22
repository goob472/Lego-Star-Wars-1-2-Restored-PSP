"""Which Force objects the line-of-sight ray lets the player use, over LSW1's levels (#167). Memory only.

Both engines refuse a Force object when a ray from the character to it meets something else (PSP 0x172390, LSW1 0x27f728),
unless the object skips the ray (PSP static +0xc bit 0x40 = .for flag byte 6; LSW1 static +0x34 bit 0x80 = its v0xe byte).
For every Force-able record with the ray (a build pile or stack: each of its groups), player 1 is put on up to 24 spots
around it, turned to it, its ray timer (character +0x748) is raised so that the engine tests it next, and the engine's
answer is read (bit in +0x74c). FREE from one spot is enough. BLOCKED = tested, never free: the player could not use it.
UNTESTED = never a candidate, with the reason (hidden at the start, done, or its state flags).
  python force_ray.py AREA [AREA ...]     "diner" = LSW1's hub, first in the list only (entered from the Cantina)
                                          MAKE_JEDI=1: also where player 1 has no Force (its type gets the Force bits)
                                          LIVE=1: give the records LSW1's flag in memory first (a build without the fix)
"""
import base64, glob, math, os, struct, sys, time
T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools'))
import forcefile
lt = C.lt
G = lambda x: x + 0x08804000
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
SRC = {os.path.basename(p).lower()[:-4]: p for p in glob.glob(os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', '*.for'), recursive=True)}
JEDI = 0x185ce8
DINER = {'id': 59, 'lsw1_name': 'map_e'}      # LSW1's hub, on LSW2's area 59: entered from the Cantina's pause menu
f = None
tot = [0, 0, 0]


def wait(n):                       # sleep most of it: the harness's wait_frames asks all the time and takes a whole core
    time.sleep(n / 60 * 0.85); f.wait_frames(max(1, n // 8))


def sweep(name):
    U = f.read_u32; A = DINER if name == 'diner' else C.AREA[name]; aid = A['id']
    lv = next((l for l in C.man['levels'] if aid in l['areas']), None)
    if name == 'diner':                  # pause -> "Dexter's Diner"
        for _ in range(5):
            f.press('start', 6); f.wait_frames(60)
            if f.menu_depth(): break
        for _ in range(min(U(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
        f.press('cross')
    for k in range(900):
        if k % 200 == 0 and name != 'diner': f.write_u32(G(S['from_diner']), lv['id'] if lv else 0); f.write_u32(lt.NEXT_LEVEL, aid)
        if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000 and U(U(lt.CUR_AREA) + 0x7fc): break
        if k % 30 == 29 and lt.area(f) != aid and name != 'diner': f.press('start')
        wait(4)
    else: print(name, 'NOT LOADED', flush=True); return
    wait(150); print('%5.0fs %s loaded' % (time.time() - T0, name), flush=True)
    V = lambda x, n=3: struct.unpack('<%df' % n, f.read(x, 4 * n))
    a = U(lt.CUR_AREA); bp, bn = U(a + 0x7f8), U(a + 0x7fc)
    blob = f.read(bp, bn * 200)
    rec = {}
    for i in range(bn):
        rec[C.cstr(f, struct.unpack_from('<I', blob, i * 200 + 8)[0], 24).lower()] = i
    rd = forcefile.read_lsw1(open(SRC[A['lsw1_name'].lower()], 'rb').read())
    p1 = U(G(0x2498dc)); ty = struct.unpack('<h', f.read(p1 + 0xf22, 2))[0]
    jedi = U(U(U(G(0x25bec8)) + 0x20) + ty * 0x48 + 0x14)
    units = {}
    for e in rd:
        i = rec.get(e['name'].decode('latin-1').lower())
        if i is None or e['type'] not in (5, 8, 9, 10, 11): continue
        st = struct.unpack_from('<I', blob, i * 200 + 0x40)[0]; w = U(st + 0xc)
        if os.environ.get('LIVE'):
            w = w | 0x40 if e.get('skipray') else w & ~0x40; f.write_u32(st + 0xc, w)
        if w & 0x40 or not w & 9: continue
        units.setdefault((e['type'], e['group']) if e['type'] in (8, 10) else e['name'], []).append((e['name'].decode('latin-1'), i))
    if not units: print('%-14s nothing with the ray' % name, flush=True); return
    if jedi not in (JEDI, G(JEDI)) and os.environ.get('MAKE_JEDI') and U(p1 + 0x748) and U(p1 + 0x74c):
        w = U(p1 + 0x64) + 4; f.write_u32(w, U(w) | 0xc)        # Rescue, Jedi_B: player 1 gets the two Force bits the chooser asks for
    elif jedi not in (JEDI, G(JEDI)): print('%-14s player 1 (type %d) is no Jedi: %d objects not tested' % (name, ty, len(units)), flush=True); return
    rd4 = lambda *ad: f.call_many([('memory.read', dict(address=f.va(x), size=n)) for x, n in ad])
    dec = lambda r: base64.b64decode(r['base64'])
    wr = lambda *ab: f.call_many([('memory.write', dict(address=f.va(x), base64=base64.b64encode(b).decode())) for x, b in ab])
    base = f.read(p1 + 0x6c, 0x48); w68, wf34 = U(p1 + 0x68), U(p1 + 0xf34); ptm, pbit = U(p1 + 0x748), U(p1 + 0x74c)

    def put(x, y, z):
        b = bytearray(base)
        for o in (0x6c, 0x90, 0x9c, 0xa8): b[o - 0x6c:o - 0x60] = struct.pack('<3f', x, y, z)
        return p1 + 0x6c, bytes(b)

    def why(i):                      # an object that never was a candidate: the chooser's own first tests (0x171eb0-0x172074)
        b = dec(rd4((bp + i * 200, 200))[0]); inst, st = struct.unpack_from('<I', b, 0x14)[0], struct.unpack_from('<I', b, 0x40)[0]
        if inst and not U(inst + 0xb8) & 2: return 'hidden'
        if struct.unpack_from('<I', b, 0x20)[0] & 0x102: return 'done'
        if U(st + 0xc) & 0x800: return 'not a target'
        return 'flags %x' % struct.unpack_from('<I', b, 0x20)[0]

    def ask(c, idx, p):              # turned to the object, its timer raised: the engine tests it next
        y = int(math.atan2(c[0] - p[0], c[2] - p[2]) / math.pi * 32768) & 0xffff; tm = ptm + 4 * idx
        wr((p1 + 0x68, struct.pack('<I', w68 & 0xffff | y << 16)), (tm, struct.pack('<f', 5000.0))); wait(3)
        a, b, c2 = map(dec, rd4((tm, 4), (pbit + 4 * (idx >> 5), 4), (p1 + 0x68, 4)))
        if struct.unpack('<f', a)[0] > 4000 or struct.unpack('<I', c2)[0] >> 16 != y: return None
        return not struct.unpack('<I', b)[0] >> (idx & 31) & 1
    free = 0; bad = []; un = []
    for key, ms in units.items():
        tested = 0; ok = False
        for n, i in ms[:4]:
            b = dec(rd4((bp + i * 200, 200))[0]); c = struct.unpack_from('<3f', b, 0x6c); idx = struct.unpack_from('<H', b, 4)[0]
            reach2 = struct.unpack_from('<f', b, 0x68)[0]
            asked = 0
            for sp in range(24):
                rad = (0.7, 0.4, 1.4)[sp // 8]; an = sp * math.pi / 4 + 0.2
                x, z = c[0] + rad * math.sin(an), c[2] + rad * math.cos(an)
                C.safe(f); wr((p1 + 0xf34, struct.pack('<I', wf34 & 0xffff00ff | 0x400)), put(x, c[1] + 0.25, z)); wait(5)
                for k in range(8):                                     # the chooser looks for objects from the ground only (+0x291)
                    gnd, p = map(dec, rd4((p1 + 0x291, 1), (p1 + 0x90, 12))); p = struct.unpack('<3f', p)
                    if gnd[0] or not sum((q - r) ** 2 for q, r in zip(p, c)) < reach2: break
                    wait(5)
                if not gnd[0] or p[0] != p[0]: continue                                # no floor within reach at this spot
                r = ask(c, idx, p)
                if r is None:
                    asked += 1
                    if asked >= 6 and not tested: break           # not a candidate: hidden, done or not ready
                    continue
                tested += 1
                if r: ok = True; break
            if ok: break
        if ok: free += 1
        elif tested: bad.append('%s x%d (%d spots)' % (ms[0][0], len(ms), tested))
        else: un.append('%s: %s' % (ms[0][0], why(ms[0][1])))
    tot[0] += free; tot[1] += len(bad); tot[2] += len(un)
    print('%5.0fs %-14s free %3d  BLOCKED %s  untested %d %s' % (time.time() - T0, name, free, bad or 0, len(un), un), flush=True)


try:
    f = C.start(); print('%5.0fs started' % (time.time() - T0), flush=True)
    for n in sys.argv[1:]:
        try: sweep(n.lower())
        except (KeyError, StopIteration) as e: print(n, 'error', repr(e), flush=True)
finally:
    print('TOTAL free %d, blocked %d, untested %d' % tuple(tot), flush=True); __import__('killmine').killmine()
