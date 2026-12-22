"""Issue #129, GoToOrigin: LSW1 measures the way to the origin on the ground plan, the PSP in 3D. PASS/FAIL from memory.

Kashyyyk_C: the clone commanders are sent to their origins (GoToOrigin) as they spawn, standing there already. At the first pass of the
PSP's distance call (0xd1284) that origin is raised by 0.6: the commander can stand under it, never at it. With LSW1's test
the command ends within a few passes; in the control (l1ar_off = 1, the PSP's test alone) it goes on.
usage: python check_origin_129.py [control]
"""
import base64, json, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; B = 0x08804000; SITE = B + 0xd1284
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
CONTROL = 'control' in sys.argv[1:]; res = []; stops = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def ask(ev, answer=True, **p):
    """one debugger request; a stop that comes in between is kept"""
    if answer: f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
    elif stops: return stops.pop(0)
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m
        if m.get('event') == 'cpu.stepping': stops.append(m)
        if m.get('event') == 'error': raise RuntimeError(m.get('message'))


try:
    f = C.start(); aid = C.AREA['kashyyyk_c']['id']; f.ws.settimeout(15)
    ask('cpu.breakpoint.add', address=SITE, enabled=True)
    for at, v in ((S['l1ar_off'], int(CONTROL)), (S['from_diner'], next(l['id'] for l in C.man['levels'] if aid in l['areas'])), (lt.NEXT_LEVEL, aid)):
        ask('memory.write_u32', address=at if at >= B else B + at, value=v)
    me, passes, flat, t0 = None, 0, None, time.time()
    while time.time() - t0 < 50 and passes < 30:
        f.ws.settimeout(6 if me else 40)
        try: ask('cpu.stepping', answer=False)
        except Exception as e:
            if 'Timeout' in type(e).__name__: break      # nobody comes by any more
            raise
        g = ask('cpu.getAllRegs')['categories'][0]; d = dict(zip(g['registerNames'], g['uintValues'])); o, ai = d['s1'], d['s2']
        if me is None:
            x, y, z = struct.unpack('<3f', base64.b64decode(ask('memory.read', address=o, size=12)['base64'])); me = ai
            ask('memory.write_u32', address=o + 4, value=struct.unpack('<I', struct.pack('<f', y + 0.6))[0])
        if ai == me:
            passes += 1; q = struct.unpack('<3f', base64.b64decode(ask('memory.read', address=ai + 0x130, size=12)['base64']))
            flat = ((q[0] - x) ** 2 + (q[2] - z) ** 2) ** .5
        ask('cpu.resume')
    check('a commander is sent to his origin', me)
    check('he stands under it', flat is not None and flat < 0.2, flat=flat and round(flat, 2))
    check('the command ends', 0 < passes < 30, passes=passes)
finally:
    __import__('killmine').killmine()
good = len(res) == 3 and all(res)
print('RESULT:', 'PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res)), '(control)' if CONTROL else ''); sys.exit(0 if good else 1)
