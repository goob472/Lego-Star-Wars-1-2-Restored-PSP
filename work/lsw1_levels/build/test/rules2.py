"""Rules not seen in the game yet, read from memory: args = jedi windows floor fx lightning"""
import sys; A = sys.argv[1:]; sys.argv = ['x']
exec(open('newrules.py').read().split("for a in sys.argv[1:]")[0])
def chars():
    b, n = U(0x25c558), struct.unpack('<i', f.read(0x25de9c, 4))[0]
    return [b + CS * i for i in range(max(0, min(n, 60))) if U(b + CS * i + 0x208) | U(b + CS * i + 0x20c)]
def defn(c): return U(U(c + 0x64) + 0x20)
def jedi():
    if not warp(262): return
    got = {}; t = time.time()
    while time.time() - t < 30:
        for c in chars():
            if S16(c + 0xf64) == 291: got[c] = (hex(U(c + 0xf08)), f.read(c + 0xd84, 1)[0], f.read(c + 0xd85, 1)[0])
        time.sleep(1)
    print('generic Jedi', len(got), 'different looks', len(set(v[0] for v in got.values())), 'green', sum(int(v[0], 16) >> 31 for v in got.values()), list(got.values())[:8])
    print('Anakin', [(S16(defn(c) + 0xea), f.read(defn(c) + 0x115, 1)[0]) for c in chars() if S16(c + 0xf64) == 92], flush=True)
    lt.shot(f, 'r2_jedi')
def windows():
    for a in (244, 237):
        if not warp(a): continue
        w = [[U(SYM['win'] + 12 * i + 4 * k) for k in range(3)] for i in range(3)]
        print(a, 'windows found', sum(1 for x in w if x[0] and (x[1] | x[2])), [[hex(v) for v in x] for x in w], flush=True)
def floor():
    if not warp(274): return
    out = {}
    t = time.time()
    while time.time() - t < 8:
        for c in chars(): out[c] = (S16(c + 0xf22), round(F(c + 0x6c), 1), round(F(c + 0x70), 1), round(F(c + 0xee4), 1) if abs(F(c + 0xee4)) < 1e6 else 'none')
        time.sleep(.5)
    print('x < 11:', [v for v in out.values() if v[1] < 11][:10]); print('x > 11:', [v for v in out.values() if v[1] >= 11][:6], flush=True)
def fx():
    names = ["YODA_HOVER_01", "JAR_JUMP", "JS_THRUST", "POD_DUST", "PodHaze", "PodDust10", "GUNSHIP_02", "DOOKU_BALL"]
    for a in (205, 224, 243, 265, 268, 312):
        if not warp(a): continue
        time.sleep(2); v = [struct.unpack('<i', f.read(SYM['fx_idx'] + 4 * k, 4))[0] for k in range(8)]
        print(a, 'effects present', [names[k] for k in range(8) if v[k] >= 0], flush=True)
def lightning():
    if not warp(312): return
    t = time.time(); last = None; asked = 0
    while time.time() - t < 80:
        for i in range(2):
            if P(i) and not f.read(SYM['lt_phase'], 1)[0] and time.time() - t > 12 * asked + 8: f.write(P(i) + 0xf35, bytes([4]))
        v = (f.read(SYM['lt_phase'], 1)[0], [(S8(c + 0xd7d), f.read(c + 0xf35, 1)[0]) for c in chars() if S16(c + 0xf64) in (98,)])
        if time.time() - t > 12 * (asked + 1) and asked < 3 and v[0] == 0:          # what SetForceLightningTarget does
            d = [c for c in chars() if S16(c + 0xf64) == 98]
            if d: W(SYM['lt_tgt'], P(0)); W(SYM['lt_c'], d[0]); asked += 1; print('  asked', asked, 'state', S8(d[0] + 0xd7d), 'player health', f.read(P(0) + 0xf35, 1)[0])
        if v[0] != last: print('%.1f' % (time.time() - t), 'phase', v[0], 'Dooku', v[1], 'player health', [f.read(P(i) + 0xf35, 1)[0] for i in range(2)], flush=True); last = v[0]
        if v[0] == 2:                                                             # follow the ball
            b = U(0x25dd54); n = U(0x25b820); t1 = time.time(); log = []
            while time.time() - t1 < 5 and f.read(SYM['lt_phase'], 1)[0] == 2:
                hit = [b + 0x220 * i for i in range(n) if U(b + 0x220 * i + 0x144) & 1 and f.read(b + 0x220 * i + 0x206, 1)[0] & 8 and f.read(b + 0x220 * i + 0x206, 1)[0] != 255]
                for p in hit: log.append((round(time.time() - t1, 2), [round(F(p + 0x30 + 4 * k), 2) for k in range(3)], 'by', f.read(p + 0x206, 1)[0], 'player', [round(F(P(0) + 0x90 + 4 * k), 2) for k in range(3)], 'health', f.read(P(0) + 0xf35, 1)[0], 'state', S8(P(0) + 0xd7d)))
            print('  ball', log[:1], '...', log[-4:]); time.sleep(.3); print('  after', f.read(P(0) + 0xf35, 1)[0], S8(P(0) + 0xd7d), 'dead', f.read(P(0) + 0x29b, 1)[0], flush=True)
        time.sleep(.05)
for a in A:
    try: globals()[a]()
    except Exception as e: print('EXC', a, type(e).__name__, e, flush=True); f = C.start(); U = f.read_u32; W = f.write_u32
print('DONE'); __import__('killmine').killmine()
