import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)); aid = int(sys.argv[1])
f.write_u32(lt.NEXT_LEVEL, aid); t0 = time.time(); last = None
while time.time() - t0 < int(sys.argv[2]):
    p1 = f.read_u32(0x2498dc); R = S['R'] + 0x20; pods = []
    if lt.area(f) == aid and p1 > 0x08800000:
        for i in range(16):
            s = R + i * 0x9c
            if f.read_u32(s + 0x94):
                c = f.read_u32(s + 0x90); d = None
                if c: a, b = F(c + 0x90, 3), F(p1 + 0x90, 3); d = round(sum((x - y) ** 2 for x, y in zip(a, b)) ** .5, 1)
                pods.append((i, f.read_u32(s + 0x88), d, round(F(s + 0x84)[0], 2)))
        row = dict(t=round(time.time() - t0), cd=round(F(S['R'])[0], 1), el=round(F(S['R'] + 4)[0], 1), spd=round(F(p1 + 0xd08)[0], 2), hp=f.read(p1 + 0xf35, 1)[0], touch=f.read_u32(S['l1pod_touches']), pods=pods)
        print(row, flush=True)
    time.sleep(2)
__import__('killmine').killmine()
