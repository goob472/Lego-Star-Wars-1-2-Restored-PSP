"""Every LSW1 play area: which track starts; a fight (player +0x378) -> the battle track; the fight over -> the calm one. Pairs of music.txt first."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; F = lambda a: struct.unpack('<f', f.read(a, 4))[0]; B = getattr(f, 'base', 0x08804000)
def cs(p):
    if not p: return None
    b = f.read(p, 64); return b.split(b'\0')[0].decode('latin1')
def S16(a): return struct.unpack('<h', f.read(a, 2))[0]
tab = U(0x25ded8); cnt = U(0x25b5b0)
def name(i):
    if i is None or i < 0: return i
    s = cs(U(tab + 0x14 * i)) or '?'; return s.replace('/', '\\').split('\\')[-1].rsplit('.', 1)[0]
P = U(0x25d7a0); n = 0
while S16(P + 0x1c * n) != -1 and n < 60: n += 1
pairs = [(name(S16(P + 0x1c * i)), name(S16(P + 0x1c * i + 2)), [round(x, 2) for x in struct.unpack('<5f', f.read(P + 0x1c * i + 8, 20))][:U(P + 0x1c * i + 4)]) for i in range(n)]
print(len(pairs), 'pairs'); [print('  ', p) for p in pairs]
now = lambda: name(S16(CUR)); CUR = int(os.environ.get('CUR', '0x242d06'), 16)
def warp(a):
    t = time.time()
    while time.time() - t < 60 and not (U(lt.NEXT_LEVEL) == 0xffffffff and abs(F(0x25cf80) + 0.1) < 1e-3): time.sleep(0.4)
    f.write_u32(lt.NEXT_LEVEL, a); t = time.time()
    while time.time() - t < 90:
        if lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff: time.sleep(5); return True
        time.sleep(0.4)
    return False
res = {}
for a in [int(x) for x in sys.argv[1:]]:
    if not warp(a): print(a, 'not reached, in', lt.area(f)); continue
    r = [now()]; st = lambda: (U(0x25e214), U(0x25e218), S16(0x242d00))
    p = U(0x2498dc); t = time.time(); seen = []
    while time.time() - t < 14:
        for k in range(2):
            c = U(0x2498dc + 4 * k)
            if c: f.write_u32(c + 0x378, p)
        if not seen or seen[-1] != now(): seen.append(now())
        time.sleep(0.03)
    for k in range(2):
        c = U(0x2498dc + 4 * k)
        if c: f.write_u32(c + 0x378, 0); f.write_u32(c + 0x368, 0)
    calm = []; t = time.time()
    while time.time() - t < 16:
        if not calm or calm[-1] != now(): calm.append(now())
        time.sleep(0.2)
    print(a, U(0x25de98), 'zone', f.read(0x36ed01, 1)[0], 'start', r[0], '| fight', seen, '| after', calm, 'state', st(), flush=True)
print('DONE'); os.system('taskkill /PID %d /F >nul 2>&1' % f.pid if getattr(f, 'pid', None) else 'taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
