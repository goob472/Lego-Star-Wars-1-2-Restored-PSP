import os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start()
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
def mem(t): a = f.read_u32(lt.CUR_AREA); c, e = f.read_u32(a + 0x104), f.read_u32(a + 0x108); print(t, 'cur %x end %x free %d KB' % (c, e, (e - c) // 1024), 'icons scene', hex(f.read_u32(a + 0x154)), flush=True)
try:
    mem('cantina'); f.press('start'); f.wait_frames(50); idx = f.read_u32(S['lsw1_pd_index'])
    for _ in range(idx): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(30); t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    time.sleep(3); mem('diner'); print('dbg', [hex(f.read_u32(S['lsw1_icdbg'] + 4 * k)) for k in range(8)]) if 'lsw1_icdbg' in S else None; print('globals', hex(f.read_u32(0x25c088)), hex(f.read_u32(0x25c07c)))
finally: __import__('killmine').killmine()
