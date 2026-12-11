"""Cantina bounty hunter missions on the current build (memory only): new game -> hub -> teleport to the table spot ->
the mission menu opens (menu depth > 0) -> select mission N -> flag 1 (mission started) and an area loads."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(R, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
f = C.start(); res = 'FAIL'
try:
    f.wait_frames(150)
    import struct
    f.write(0x08804000 + 0xff7a0, struct.pack('<II', 0x03e00008, 0x24020001))   # test only: GAME_char_unlocked -> 1 (Han + Greedo gate)
    f.wait_frames(30)
    f.teleport(23.701, 0.211, -20.829, hold=0.4)
    t0 = time.time()
    while time.time() - t0 < 12 and f.menu_depth() == 0: time.sleep(0.2)
    print('menu depth', f.menu_depth(), 'flag', f.flag(), 'sel', f.read_u32(S['bh_menu_sel']), flush=True)
    if f.menu_depth() > 0:
        f.wait_frames(30)
        cur = f.read_u32(S['bh_menu_sel']); d = (n - 1) - cur
        if cur < 10 and d: f.press_seq(['right' if d > 0 else 'left'] * abs(d), frames=4, gap=4); f.wait_frames(10)
        print('cursor', f.read_u32(S['bh_menu_sel']), flush=True)
        a0 = lt.area(f); f.press('cross'); t0 = time.time()
        while time.time() - t0 < 15 and f.flag() != 1: time.sleep(0.2)
        print('flag', f.flag(), 'state', f.read_u32(S['bh_flag_state']), flush=True)
        if f.flag() == 1:
            f.wait_frames(240); f.press('start'); t0 = time.time()
            while time.time() - t0 < 60 and (lt.area(f) in (a0, 0, 0xffffffff) or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff): time.sleep(0.5)
            f.wait_frames(120)
            print('mission area', lt.area(f), 'flag', f.flag(), 'menu', f.menu_depth(), 'player %#x' % f.player(), flush=True)
            if lt.area(f) not in (a0, 0, 0xffffffff) and f.flag() == 1 and f.player() > 0x08800000: res = 'PASS'
except Exception as e: print('EXC', str(e)[:200])
print('RESULT bounty mission', n, res)
__import__('killmine').killmine()
