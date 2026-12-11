import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['jedi_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 200, presses_max=0), flush=True)
c = f.read_u32(S['jb_o'])
show = lambda tag: print(tag, 'chr %x hp %d dead %d f20c %08x st %d' % (c, f.read(c + 0xf35, 1)[0], f.read(c + 0x29b, 1)[0], f.read_u32(c + 0x20c), f.read(S['jb_o'] + 12, 1)[0]), flush=True)
show('before')
w = f.read_u32(c + 0xf34); f.write_u32(c + 0xf34, w & 0xffff00ff)
show('written')
for i in range(5): time.sleep(1); show('t+%d' % (i + 1))
__import__('killmine').killmine()
