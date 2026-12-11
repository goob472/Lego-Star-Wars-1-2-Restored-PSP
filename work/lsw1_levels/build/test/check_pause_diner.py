"""Cantina hub: pause -> last entry "Dexter's Diner" -> the Diner (area 59) loads. Menu presses only."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; f = C.start(); D = os.environ.get('SHOTDIR', '.')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
IDX = S['lsw1_pd_index'] + 0x08804000 if S['lsw1_pd_index'] < 0x08000000 else S['lsw1_pd_index']
print('hub area', lt.area(f), 'menu depth', f.menu_depth())
f.press('start'); f.wait_frames(50); idx = f.read_u32(IDX)
print('pause open: depth', f.menu_depth(), 'Diner entry index', idx if idx < 100 else -1, flush=True)
wincap.grab(os.path.join(D, 'pause_diner.png'), 0.6)
if idx < 100 and 'quit' in sys.argv:          # the entry below ours must still be Quit (opens its confirm dialog)
    for _ in range(idx + 1): f.press('down'); f.wait_frames(15)
    f.press('cross'); f.wait_frames(40); print('Quit entry chosen: menu depth', f.menu_depth(), 'next', hex(f.read_u32(lt.NEXT_LEVEL)), flush=True)
    wincap.grab(os.path.join(D, 'pause_quit.png'), 0.6)
elif idx < 100:
    for _ in range(idx): f.press('down'); f.wait_frames(15)
    wincap.grab(os.path.join(D, 'pause_diner_sel.png'), 0.6)
    f.press('cross'); f.wait_frames(30)
    print('after choosing: depth', f.menu_depth(), 'next', hex(f.read_u32(lt.NEXT_LEVEL)), flush=True)
    t0 = time.time()
    while time.time() - t0 < 120 and not (lt.area(f) == 59 and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(0.5)
    time.sleep(4); print('RESULT area', lt.area(f), 'player', hex(f.player()), 'PASS' if lt.area(f) == 59 and f.player() > 0x08800000 else 'FAIL', flush=True)
    wincap.grab(os.path.join(D, 'pause_diner_end.png'), 0.6)
    for k, x in enumerate((-10.99, -9.56, -7.29, -12.5)):
        f.teleport(x, 0.05, 0.7, hold=0.5); time.sleep(4); wincap.grab(os.path.join(D, 'diner_win%d.png' % k), 0.5)
__import__('killmine').killmine()
