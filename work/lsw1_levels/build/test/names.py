"""List the special object names (and anim state) of the loaded LSW1 scene."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
ok = lambda x: 0x08800000 < x < 0x0c000000
def cs(p): return f.read(p, 40).split(b'\0')[0].decode('latin1') if ok(p) else '?'
for a in map(int, sys.argv[1].split(',')):
    f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
    while time.time() - t0 < 110 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
    time.sleep(2); ar = U(lt.CUR_AREA); sc = U(ar + 0x144); b = U(sc + 0x1b8); n, p = U(b + 0x6c), U(b + 0x70); L = []
    for i in range(min(n, 400)):
        r = struct.unpack('<52I', f.read(p + i * 0xd0, 0xd0)); L.append('%s fl%x c4=%x c8=%x' % (cs(r[0xb4 // 4]), r[0xb8 // 4], r[0xc4 // 4], r[0xc8 // 4]))
    pat = sys.argv[2].split(',') if len(sys.argv) > 2 else ['']
    print('N', a, 'specials', n, [x for x in L if any(q in x for q in pat)][:90], flush=True)
    if a == 244: print('N kc', f.read(S['kc'], 64).hex(), 'n', f.read(S['kc'] + 4 * 16 * 12, 4).hex())
__import__('killmine').killmine()
