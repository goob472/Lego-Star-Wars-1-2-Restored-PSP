import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a: struct.unpack('<f', f.read(a, 4))[0]; f.write_u32(lt.NEXT_LEVEL, 266); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 266 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
t0 = time.time(); last = None; done = 0
while time.time() - t0 < 75:
    p = U(0x2498dc)
    if p < 0x08800000: time.sleep(.2); continue
    s = dict(st=f.read(S['l1v_gb_st'], 1)[0], cd=round(F(S['l1v_gb_cd'])), clk=round(F(S['l1v_gb_clock'])), dst=f.read(S['l1v_death_st'], 1)[0], rs=U(S['l1v_restarts']), idx=struct.unpack('<b', f.read(p + 0x641, 1))[0], dead=f.read(p + 0x29b, 1)[0], hp=f.read(p + 0xf35, 1)[0], pos=[round(struct.unpack('<f', f.read(p + 0x6c + 4 * k, 4))[0]) for k in range(3)], area=lt.area(f))
    k = (s['st'], s['dst'], s['rs'], s['dead'], s['idx'])
    if k != last: print('T %.1f' % (time.time() - t0), s, flush=True); last = k
    if s['st'] == 1 and s['cd'] > 40 and not done: f.write(S['l1v_gb_cd'], struct.pack('<f', 1.0)); done = 1
    time.sleep(.3)
print('T end', s); __import__('killmine').killmine()
