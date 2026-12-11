"""Cruiser_C (272): Dooku's ForceFreeze after the cancel change. HP 5 starts his phase 2; the freeze follows 5 s later.
Reports every hold: length, Dooku's hit points before / after, his force target (+0xc40) at the end."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; b1 = lambda a: f.read(a, 1)[0]; v3 = lambda a: struct.unpack('<3f', f.read(a, 12))
f.write_u32(lt.NEXT_LEVEL, 272); t0 = time.time()
while time.time() - t0 < 120 and not (lt.area(f) == 272 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.3)
time.sleep(10); arr = U(0x25c558); cs = [arr + i * 0xf68 for i in range(40)]
def live(c): return 0x08800000 <= U(c + 0x64) < 0x0c000000
P = [U(0x2498dc), U(0x2498e0)]; d = None
for c in cs:
    if live(c) and c not in P and b1(c + 0xf35) == 6: d = c
if not d: print('Dooku not found', [(hex(c), b1(c + 0xf35)) for c in cs if live(c)]); sys.exit()
print('players', [hex(p) for p in P], 'Dooku', hex(d), 'pos', [round(x, 1) for x in v3(d + 0x6c)], flush=True)
ok = lambda q: 0x08800000 <= q < 0x0c000000
def phase():
    """script state name: any word of the creature (or one level below) that points at a "Phase.." string"""
    cr = U(d + 4); raw = struct.unpack('<128I', f.read(cr, 512)); out = []
    for i, q in enumerate(raw):
        if not ok(q): continue
        try: blk = f.read(q, 64)
        except Exception: continue
        if blk[:5] in (b'Phase', b'phase'): out.append((i * 4, blk.split(bytes(1))[0].decode('latin-1')))
        for k in range(0, 64, 4):
            r, = struct.unpack_from('<I', blk, k)
            if ok(r):
                try: t = f.read(r, 32)
                except Exception: continue
                if t[:5] in (b'Phase', b'phase'): out.append((i * 4, k, t.split(bytes(1))[0].decode('latin-1')))
    return out[:6]
def status(tag): print(tag, 'Dooku', [round(x, 2) for x in v3(d + 0x6c)], 'hp', b1(d + 0xf35), 'st', hex(b1(d + 0xd7d)), 'fx', hex(U(d + 0xc40)), 'P1', [round(x, 2) for x in v3(P[0] + 0x6c)], hex(b1(P[0] + 0xd7d)), 'P2', [round(x, 2) for x in v3(P[1] + 0x6c)], 'script', phase(), flush=True)
status('start'); f.write(d + 0xf35, bytes([5])); was = [None, None]; t0 = time.time(); tele = 0; n = 0; ls = 0; seen = None; hist = []
while time.time() - t0 < 20:
    if 8 < time.time() - t0 < 14:
        cr = U(d + 4); q = U(cr + 8); nm = C.cstr(f, U(q + 24), 40); tm = None
        key = (nm, hex(q)); 
        if key != seen: print('   %.2f' % (time.time() - t0), key, 'cr', hex(cr), 'cr words', [hex(x) for x in struct.unpack('<16I', f.read(cr, 64))], flush=True); seen = key
        fl = struct.unpack('<32f', f.read(cr, 128)); hist.append(fl)
    raw = [b1(p + 0xd7d) for p in P]; hp = b1(d + 0xf35)
    for i in (0, 1):
        if raw[i] == 0x1f and was[i] is None: was[i] = (time.time(), hp)
        elif raw[i] != 0x1f and was[i]:
            n += 1; print('t=%.0f hold P%d %.2f s hp %d -> %d state %#x target %#x' % (time.time() - t0, i + 1, time.time() - was[i][0], was[i][1], hp, raw[i], U(d + 0xc40)), flush=True); was[i] = None
    if time.time() - ls > 5: ls = time.time(); status('t=%.0f' % (ls - t0))
    for p in P:
        if f.read(p + 0xf35, 1)[0] < 3: f.write(p + 0xf35, bytes([4]))
    if time.time() - tele > 1.5 and not any(was):
        x, y, z = v3(d + 0x6c); q = v3(P[0] + 0x6c); tele = time.time()
        if abs(q[0] - x) + abs(q[2] - z) > 1.2: f.teleport(x + 0.5, y + 0.05, z, hold=0.05)
    if hp in (1, 2, 3, 4) and n < 4: f.write(d + 0xf35, bytes([5]))
print('timer', [round(h[9], 3) for h in hist[:60]]); print('floats that grew:', [(hex(i * 4), round(hist[0][i], 2), round(hist[-1][i], 2)) for i in range(32) if hist and 0.5 < hist[-1][i] - hist[0][i] < 50]); print('RESULT holds', n, 'hp', b1(d + 0xf35)); __import__('killmine').killmine()
