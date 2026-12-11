"""Dogfight_A smoke + wave check (memory only): l1v_df_t / clock / speed / ship count, P1 path fields, area"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 60
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['dogfight_a']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 200, presses_max=0))
t0 = time.time()
while time.time() - t0 < secs:
    p = f.read_u32(0x2498dc)
    pf = (struct.unpack('b', f.read(p + 0x641, 1))[0], round(f.read_f32(p + 0x66c), 2), [round(f.read_f32(p + o), 1) for o in (0x6c, 0x70, 0x74)]) if p > 0x08800000 else None
    print('t=%3d df_t %.2f clock %.2f spd %.2f nchars %d area %d p1 %s' % (time.time() - t0, f.read_f32(S['l1v_df_t']), f.read_f32(S['l1v_df_clock']),
          f.read_f32(S['l1v_df_spd']), f.read_u32(S['l1v_df_nchars']), lt.area(f), pf), flush=True)
    time.sleep(3)
__import__('killmine').killmine()
