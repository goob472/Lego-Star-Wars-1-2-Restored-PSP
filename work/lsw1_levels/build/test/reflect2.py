"""Ground table and mirror images with the built game: Diner, Negotiations_C, Kashyyyk_A, then LSW2's Cantina again."""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shop_pages.py'), encoding='utf-8').read()
exec(src[:src.index("try:\n    enter_diner()")])
U = f.read_u32; F = f.read_f32; T = 0x2533b8
tab = lambda: [(i, round(F(T + 8 * i), 2), hex(U(T + 8 * i + 4) >> 16)) for i in (2, 9, 14, 15, 16, 17, 23, 27)]
cs = lambda: [(struct.unpack('<h', f.read(c + 0xf22, 2))[0], round(F(c + 0x70), 2), round(F(c + 0xee4), 2) if F(c + 0xee4) < 1e6 else '-', f.read(c + 0x295, 1)[0]) for c in (U(0x25c558) + 0xf68 * i for i in range(12)) if U(c + 0x208)]
def go(a):
    f.write_u32(lt.NEXT_LEVEL, a); t = time.time()
    while time.time() - t < 90 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(14)
try:
    print('cantina', tab()); enter_diner(); f.teleport(0, .05, 4, hold=.5); f.wait_frames(200)
    print('diner', tab()); print(cs(), flush=True); shot('r2_diner')
    for a in (205, 234, 282, 60):
        go(a); print(a, tab()); print(cs(), flush=True); shot('r2_%d' % a)
finally: __import__('killmine').killmine()
