"""Ship attitude: drawn matrix (+0xc8) of every dogfight ship against its flight path and spline roll; players' bank with the stick held right."""
import os, sys, time, struct, math, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32
def go(a):
    f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < 110 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.5)
    time.sleep(6)
def stick(x):
    f.ws.send(json.dumps(dict(event='input.analog.send', x=x, y=0.0, stick='left', ticket='a')))
    while json.loads(f.ws.recv()).get('event') != 'input.analog.send': pass
nrm = lambda v: [x / (math.sqrt(sum(y * y for y in v)) or 1) for x in v]
go(268); n = good = rolled = rgood = 0; worst = 1; t0 = time.time()
while time.time() - t0 < 40:
    blob = f.read(S['l1v_df_ship'], 96 * 100)
    for k in range(96):
        r = blob[k * 100:k * 100 + 100]; c = struct.unpack_from('<I', r, 0x14)[0]
        if not r[0] or not 0x08800000 <= c < 0x0c000000: continue
        v = struct.unpack_from('<3f', r, 0x24); w = struct.unpack_from('<f', r, 0x3c)[0]
        if sum(x * x for x in v) < 1: continue
        m = struct.unpack('<12f', f.read(c + 0xc8, 48)); d = -sum(a * b for a, b in zip(nrm(m[8:11]), nrm(v))); roll = struct.unpack('<h', f.read(c + 0x28c, 2))[0]
        n += 1; good += d > .95; worst = min(worst, d)
        if abs(roll) > 1500: rolled += 1; rgood += (-nrm(m[0:3])[1]) * math.sin(roll * math.pi / 32768) > 0
    time.sleep(.1)
print('SHIPS samples', n, 'on path', good, 'worst %.3f' % worst, 'banked', rolled, 'right way', rgood, flush=True)
for a, nm in ((268, 'dogfight'), (265, 'gunship_a'), (266, 'gunship_b')):
    if a != 268: go(a)
    out = []
    for x in (0.0, 1.0, -1.0, 0.0):
        t = time.time(); stick(x)
        while time.time() - t < 1.5: stick(x); time.sleep(.1)
        p = U(0x2498dc); m = struct.unpack('<12f', f.read(p + 0xc8, 48)); b = struct.unpack('<h', f.read(p + 0xd4e, 2))[0]
        out.append((x, 'bank %.0f deg' % (b * 360 / 65536), 'drawn tilt %.2f' % nrm(m[0:3])[1], 'mode', f.read(p + 0xf30, 1)[0], 'pitch', struct.unpack('<h', f.read(p + 0x288, 2))[0], 'sock', struct.unpack('<2h', f.read(p + 0x664, 4)), 'yaw', struct.unpack('<h', f.read(p + 0x28a, 2))[0]))
    print('PLAYER', nm, out, flush=True)
__import__('killmine').killmine()
