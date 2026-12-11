import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)); f.write_u32(lt.NEXT_LEVEL, 273); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 273 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
def lift():
    o = U(S['cd_lift'] + 8); c4 = U(o + 0xc4); base = [round(x, 1) for x in F(o + 0x70, 3)]
    return dict(base=base, anim=[round(x, 1) for x in F(c4 + 0x30, 3)] if 0x08800000 < c4 < 0x0c000000 else None, t=round(F(c4 + 0x4c)[0], 1) if 0x08800000 < c4 < 0x0c000000 else None, fl=hex(U(c4 + 0x50)) if 0x08800000 < c4 < 0x0c000000 else None, spd=F(c4 + 0x40)[0] if 0x08800000 < c4 < 0x0c000000 else None)
for k in range(28):
    p = U(0x2498dc); print('C %.1f' % (time.time() - t0), 'chase', f.read(S['cd_chase'], 1)[0], 'restarting', f.read(S['cd_restarting'], 1)[0], lift(), 'P1', [round(x, 1) for x in F(p + 0x6c, 3)], 'dead', f.read(p + 0x29b, 1)[0], 'plat', struct.unpack('<h', f.read(p + 0x28e, 2))[0], 'of', struct.unpack('<i', f.read(S['cd_plat'], 4))[0], flush=True)
    if k == 14:
        lz = lift()['anim'] or lift()['base']
        for off in (0x6c, 0x90, 0x9c, 0xa8): f.write(p + off, struct.pack('<3f', F(p + 0x6c)[0], F(p + 0x70)[0] + .3, lz[2] + 2))
    time.sleep(1)
__import__('killmine').killmine()
