"""Maul's status screen where the ending route must NOT apply: from the Cantina (from_diner -1), and from the Diner in free play."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
s32 = lambda v: v - (1 << 32) if v >> 31 else v
for case, dn, fp, want in (('story from Diner (control)', 29, 0, 29), ('Cantina', 0xffffffff, 0, -1), ('Diner free play', 29, 1, -1)):
    f = C.start()
    def loaded(a, secs=150):
        t0 = time.time()
        while time.time() - t0 < secs:
            if lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: return True
            time.sleep(0.4)
        return False
    f.write_u32(S['from_diner'], dn); f.write_u32(lt.NEXT_LEVEL, int(sys.argv[1])); a = loaded(int(sys.argv[1])); time.sleep(6)
    if fp: f.write_u32(0x25c330, 1)
    f.write_u32(lt.NEXT_LEVEL, 183); b = loaded(183); time.sleep(5); e = s32(f.read_u32(S['lsw1_sm_end_level'])); ctx = s32(f.read_u32(S['ctx_level']))
    t0 = time.time(); to = None
    while time.time() - t0 < 130:
        if time.time() - t0 > 25: f.press('cross')
        n = f.read_u32(lt.NEXT_LEVEL)
        if n != 0xffffffff or lt.area(f) not in (183,): to = n if n != 0xffffffff else lt.area(f); break
        time.sleep(0.5)
    print('CASE', case, 'loaded', a, b, 'end_level', e, 'ctx', ctx, 'leaves to', to, 'PASS' if a and b and e == want and (to == 293) == (want == 29) and to is not None else 'FAIL', flush=True)
__import__('killmine').killmine()
