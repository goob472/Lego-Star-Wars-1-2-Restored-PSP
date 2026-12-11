import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['jedi_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 200, presses_max=0), flush=True)
for i in range(12):
    try:
        f.wait_frames(30, timeout=5) if 'timeout' in f.wait_frames.__code__.co_varnames else f.wait_frames(30)
        fr = 'frames ok'
    except Exception as e: fr = 'frames FAIL %s' % str(e)[:60]
    print(i, fr, 'jb_t %.2f phase %d ngp %d' % (f.read_f32(S['jb_t']), f.read_u32(S['jb_phase']) & 0xffff, f.read_u32(S['jb_ngp'])), 'dt %.4f' % f.read_f32(0x25de28), flush=True)
    time.sleep(1)
__import__('killmine').killmine()
