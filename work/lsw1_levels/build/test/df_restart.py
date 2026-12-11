"""Dogfight: kill P1, then follow the restart: death cut, area reload, placement, rail."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a, n=1: struct.unpack('<%df' % n, f.read(a, 4 * n)); A = int(sys.argv[1]); f.write_u32(lt.NEXT_LEVEL, A); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == A and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
time.sleep(6); p = U(0x2498dc); t0 = time.time(); last = None
f.write(p + 0xf35, bytes([1])); KILL = os.environ.get('DIE')
while time.time() - t0 < float(os.environ.get('SECS', 60)):
    p = U(0x2498dc); dp = U(0x381a40)
    if p < 0x08800000: time.sleep(.2); continue
    if KILL and time.time() - t0 > 4 and not f.read(p + 0x29b, 1)[0] and last and last[2] == 0 and last[5] == 0: f.write(p + 0xf35, bytes([1]))
    s = dict(idx=struct.unpack('<b', f.read(p + 0x641, 1))[0], path=round(F(p + 0x66c)[0]), pos=[round(v, 1) for v in F(p + 0x6c, 3)], dead=f.read(p + 0x29b, 1)[0], hp=f.read(p + 0xf35, 1)[0], dst=f.read(S['l1v_death_st'], 1)[0], placed=f.read(S['l1v_mv'] + 12, 1)[0], clk=round(F(S['l1v_df_clock'])[0]), cut=U(0x25cfac), dp=[round(v, 1) for v in F(dp, 3)] if dp > 0x08800000 else dp, play=round(F(0x25cf80)[0], 1), rs=U(S['l1v_restarts']), nsock=f.read(p + 0x66a, 1)[0], area=hex(U(lt.CUR_AREA)))
    k = (s['idx'], s['dead'], s['dst'], s['placed'], s['hp'], s['rs'])
    if k != last or int(time.time() - t0) % 8 == 0: print('T %.1f' % (time.time() - t0), s, flush=True); last = k
    time.sleep(.5)
__import__('killmine').killmine()
