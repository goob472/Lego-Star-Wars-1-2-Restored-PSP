"""Status screen menu after LSW1 endings (lsw1_statusmenu.c): memory only.
story, not the episode's last chapter: res+0x96 (0x253b26) = 1 and text 55 -> the LSW1 string; free play: 0x253b26 = 0."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; out = {}
for name, want26 in (('retake_g', 1), ('retake_g_fp', 0), ('kashyyyk_d', 1)):
    try:
        ok = C.run(name, C.CASES[name]); f = lt.attach(); v = None
        t0 = time.time()
        while time.time() - t0 < 40:
            v = dict(lvl=f.read(0x253b84, 1)[0], nxt=f.read(0x253b85, 1)[0], two=f.read(0x253b26, 1)[0], first=f.read(0x253b30, 1)[0],
                     t55=f.read_u32(0x36f044), l55=f.read_u32(0x36ff78), t56=f.read_u32(0x36f048), l56=f.read_u32(0x36ff7c), hint=f.read_u32(0x36ff8c), area=lt.area(f))
            if v['two'] == want26 and v['lvl'] >= 32: break
            time.sleep(1)
        res = ok and v['two'] == want26 and v['t55'] == v['l55'] and v['t56'] == v['l56'] and v['l55'] != 0
        out[name] = res; print(name, 'PASS' if res else 'FAIL', {k: (hex(x) if x > 255 else x) for k, x in v.items()}, flush=True)
    except Exception as e: out[name] = False; print(name, 'FAIL exception', str(e)[:150], flush=True)
__import__('killmine').killmine()
print('RESULT', 'PASS' if all(out.values()) else 'FAIL', out)
