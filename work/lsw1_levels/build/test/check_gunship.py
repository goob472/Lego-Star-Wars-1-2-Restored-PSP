"""Gunship_A/B checks (memory only). usage: check_gunship.py a|b|bfail"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
mode = sys.argv[1]
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['gunship_a' if mode == 'a' else 'gunship_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 200, presses_max=0))
fl = lambda v: struct.unpack('<I', struct.pack('<f', v))[0]
t0 = time.time(); done = False
while time.time() - t0 < 90:
    p = f.read_u32(0x2498dc); q = f.read_u32(0x2498e0)
    pl = [(struct.unpack('b', f.read(c + 0x641, 1))[0], round(f.read_f32(c + 0x66c), 2), f.read(c + 0x29b, 1)[0], [round(f.read_f32(c + o), 1) for o in (0x6c, 0x70, 0x74)]) if c > 0x08800000 else None for c in (p, q)]
    if mode == 'a':
        print('t=%3d ga_st %d p %s area %d' % (time.time() - t0, f.read_u32(S['l1v_ga_st']) & 0xff, pl, lt.area(f)), flush=True)
    else:
        st, sub = f.read_u32(S['l1v_gb_st']) & 0xff, f.read_u32(S['l1v_gb_sub']) & 0xff
        print('t=%3d gb_st %d sub %d cd %.2f clock %.2f p %s area %d' % (time.time() - t0, st, sub, f.read_f32(S['l1v_gb_cd']), f.read_f32(S['l1v_gb_clock']), pl, lt.area(f)), flush=True)
        if mode == 'bfail' and st == 1 and not done: f.write_u32(S['l1v_gb_cd'], fl(1.5)); done = True
    time.sleep(2)
__import__('killmine').killmine()
