"""Items 2,5-9 in game, one client: sprites 772, stand-ins, sound preload, character LOD, model table health.
usage: check_items.py area[,x,y,z] ...   Memory + window captures (SHOTDIR)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; D = os.environ.get('SHOTDIR', '.')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
U = lambda a: f.read_u32(a)
F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)) if n > 1 else struct.unpack('<f', f.read(a, 4))[0]
OK = lambda p: 0x08800000 <= p < 0x0c000000
def say(*a): print('[%s]' % time.strftime('%H:%M:%S'), *a, flush=True)
def health():
    T = U(0x25bec8); lo, hi, tab = U(T + 0xc), U(T + 0x10), U(T + 0x18); base, cur, end = U(0x25c0a0), U(0x25c0a4), U(0x25c0a8)
    bad = []
    if OK(tab) and 0 <= lo <= hi < 2000:
        raw = f.read(tab + lo * 0x54, (hi - lo) * 0x54) if hi > lo else b''
        for i in range(hi - lo):
            m = struct.unpack_from('<I', raw, i * 0x54 + 4)[0]
            if m and not (base <= m < cur and (U(m + 0x10) & 3) == 1): bad.append((lo + i, hex(m)))
    return dict(models=hi - lo, bad=bad[:6], pool_free=end - cur, ok=not bad and cur <= end)
def chars():
    arr, out = U(0x25c558), []
    for i in range(64):
        c = arr + i * 0xf68
        if not OK(c): break
        t = U(c + 0x64)
        if OK(t) and OK(U(t + 0x20)): out.append(c)
    return out
def lod():
    seen = {}
    for c in chars():
        d = U(U(c + 0x64) + 0x20); 
        if not OK(d) or d in seen: continue
        ty = struct.unpack('<h', f.read(c + 0x60, 2))[0]
        seen[d] = (ty, round(F(d + 0xb8), 2), round(F(d + 0xbc), 2), round(F(c + 0xeec), 1), hex(U(c + 0xf08)))
    return list(seen.values())
def sfx():
    n = struct.unpack('<i', f.read(S['l1sp_last_n'], 4))[0]; a = U(S['l1sp_last_area']); hand = U(0x25d3a4); miss = 0; on = 0
    mask = f.read(0x2c12bc, 128)
    for i in range(930):
        if mask[i >> 3] >> (i & 7) & 1:
            on += 1
            if struct.unpack('<h', f.read(hand + 2 * i, 2))[0] == -1: miss += 1
    return dict(area=a, marked=n, files_on=on, without_handle=miss, files=U(0x25b598))
def warp(aid):
    t0 = time.time()
    while time.time() - t0 < 60 and not (U(lt.NEXT_LEVEL) == 0xffffffff and abs(F(0x25cf80) + 0.1) < 1e-3 and f.player() > 0x08800000): time.sleep(0.3)
    h = health(); f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(0.3)
    return h, lt.area(f) == aid
f = C.start(); res = {}
def tracks():
    T, n = U(S['l1trk_tab']), U(S['l1trk_n']); nm = lambda i: C.cstr(f, U(T + i * 20), 60)
    h = struct.unpack('<2h', f.read(0x25b110, 4)); cur = struct.unpack('<h', f.read(0x242d06, 2))[0]
    return dict(n=n, first=nm(0), last=nm(n - 1), end=hex(U(T + n * 20 + 12)), stream_handles=h, playing=(cur, nm(cur) if 0 <= cur < n else None), state=struct.unpack('<h', f.read(0x242d00, 2))[0])
say('hub', tracks(), 'handles cap', U(0x25d394))
for job in sys.argv[1:]:
    p = job.split(','); name = p[0]; aid = C.AREA[name]['id']
    try:
        h, ok = warp(aid); time.sleep(8)
        say('==', name, aid, 'loaded', ok, 'before', h, 'now', health())
        say('  sfx', sfx())
        say('  lod', lod()); say('  music', tracks())
        if len(p) >= 4:
            x, y, z = map(float, p[1:4]); f.teleport(x, y, z, hold=1.5); time.sleep(2)
        s0 = struct.unpack('<4I', f.read(S['l1spr772_stat'], 16)); time.sleep(1.0); s1 = struct.unpack('<4I', f.read(S['l1spr772_stat'], 16))
        l = struct.unpack('<8f', f.read(S['l1spr772_last'], 32)); say('  spr772 per s fills/sprites/dropped/skipped', [b - a for a, b in zip(s0, s1)], 'last', ['%.4g' % v for v in l], 'l1spr', struct.unpack('<4I', f.read(S['l1spr_stat'], 16)))
        for k in range(int(os.environ.get('SHOTS', '2'))): wincap.grab(os.path.join(D, 'it_%s_%d.png' % (name, k)), 0.5); time.sleep(1.2)
        if aid == 245:
            a = U(lt.CUR_AREA); say('  teleports', U(a + 0x1ac), hex(U(a + 0x1a8)))
        if aid == 272:
            t0 = time.time(); early = holds = 0; was = None; dist = []
            while time.time() - t0 < 75:
                q = f.player(); st = f.read(q + 0xd7d, 1)[0]
                if st == 0x1f and was is None: was = time.time(); holds += 1
                if st != 0x1f and was is not None: dist.append(round(time.time() - was, 2)); was = None
                time.sleep(0.03)
            say('  force freeze holds', holds, 'lengths', dist)
        if aid == 199:
            a = U(lt.CUR_AREA); t0 = time.time(); hist = []
            while time.time() - t0 < 60:
                cs = [(c, struct.unpack('<h', f.read(c + 0x60, 2))[0], [round(v, 1) for v in F(c + 0x6c, 3)]) for c in chars()]
                hist.append({c: (t, ps) for c, t, ps in cs}); time.sleep(5)
            for c in hist[-1]: say('   char', hex(c), hist[-1][c][0], [h_[c][1] for h_ in hist if c in h_][::3])
            n = U(a + 0x1100); lst = U(a + 0x10d8); say('  studs', n, 'active', sum(1 for i in range(min(n, 300)) if f.read(lst + i * 0x34 + 0x2e, 1)[0]))
        res[name] = ok
    except Exception as e: say('EXC', name, str(e)[:200]); res[name] = False; break
say('RESULT', res); __import__('killmine').killmine()
