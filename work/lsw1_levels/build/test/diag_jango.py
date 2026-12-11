"""diagnostic: Kamino_E fight start step by step (which step hangs the game)."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
aid = C.AREA['kamino_e']['id']
f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
KE = int([l.split()[0] for l in open('work/inject/out_lsw1/blob_symbols.txt') if l.split()[1:] == ['ke']][0], 16)
f.write_u32(KE + 4, 0); print('hearts handle zeroed')
print(C.cut_finished(f, 'ep2_jango_intro'))
t0 = time.time()
while time.time() - t0 < 90:
    try:
        hearts = f.read_u32(KE + 4)
        sh = None
        print('t=%2d area %d bad %s ShowHearts %s frame %d' % (time.time() - t0, lt.area(f), C.char_flag(f, 54, 0x208, 1), sh,
              f.read_u32(0x25c4a0) & 0), flush=True)
    except Exception as e:
        print('t=%2d EXC %s' % (time.time() - t0, e)); break
    time.sleep(1)
__import__('killmine').killmine()
