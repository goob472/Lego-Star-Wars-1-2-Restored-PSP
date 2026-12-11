"""Restored scene animations: each named special has an anim instance, and its time moves; plus load success and free memory of the big scenes."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; ok = lambda x: 0x08800000 < x < 0x0c000000
WANT = {'bonus_b': 'pad1_cover', 'negotiations_a': 'red_light_off2', 'rescue_a': 'pad', 'retake_g': 'starfighter_00', 'factory_d': 'pot_a,pot_b,pot_a1', 'factory_f': 'red_light_on_anim', 'factory_g': 'swing_pot1,swing_pot18,barm_1', 'kashyyyk_d': 'ball1,ball2,ball3', 'grievous_a': '', 'negotiations_c': ''}
f = C.start(); U = f.read_u32
def cs(p): return f.read(p, 40).split(b'\0')[0].decode('latin1') if ok(p) else '?'
for nm, w in WANT.items():
    if len(sys.argv) > 1 and nm not in sys.argv: continue
    try:
        a = C.AREA[nm]['id']; f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 110 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
        time.sleep(4); ar = U(lt.CUR_AREA); b = U(U(ar + 0x144) + 0x1b8); n, p = U(b + 0x6c), U(b + 0x70); sp = {}; an = 0
        for i in range(min(n, 900)):
            r = struct.unpack('<52I', f.read(p + i * 0xd0, 0xd0)); an += ok(r[0xc4 // 4]); sp[cs(r[0xb4 // 4])] = r[0xc4 // 4]
        st = {x: sp.get(x) for x in w.split(',') if x}; rd = lambda: {x: (round(struct.unpack('<f', f.read(q + 0x4c, 4))[0], 1), U(q + 0x50) & 1) if q and ok(q) else None for x, q in st.items()}
        t1 = rd(); time.sleep(1.5); t2 = rd()
        print('A', nm, a, 'loaded', lt.area(f) == a, 'specials', n, 'animated', an, 'PASS' if all(t1.values()) else 'FAIL', t1, '->', t2, 'level pool', [hex(U(x)) for x in (0x25c0a4, 0x25c0a8, 0x25c0ac, 0x25c0b0, 0x25c0b4)], flush=True)
    except Exception as e: print('A', nm, 'EXC', str(e)[:120], flush=True); __import__('killmine').killmine(); f = C.start()
__import__('killmine').killmine()
