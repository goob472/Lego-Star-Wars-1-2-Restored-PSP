"""Characters mirrored in the floor: Diner with the bit off / on, Negotiations for comparison. Pictures of the window, values from memory."""
import os
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shop_pages.py'), encoding='utf-8').read()
exec(src[:src.index("try:\n    enter_diner()")])
import struct
U = f.read_u32; F = f.read_f32; BIT = 0x2533b8 + 8 * 2 + 4
def state(n):
    P = f.player(); print(n, 'pos', [round(F(P + o), 2) for o in (0x90, 0x94, 0x98)], 'surface', f.read(P + 0x295, 1)[0], 'mirror plane', round(F(P + 0xee4), 2), 'range2', round(F(0x252868 - 0x5038), 1), 'bits', hex(U(BIT) >> 16), 'fps', f.read(0x25df20, 4).hex(), flush=True)
def bit(on): w = U(BIT); f.write_u32(BIT, (w | 0x20000) if on else (w & ~0x20000))
try:
  enter_diner()
  for k, (x, z) in enumerate(((0, 0), (0, 4), (4, 0), (0, -4), (-4, -3), (4, 4), (2, 8), (-9, -1))):
      f.teleport(x, 0.05, z, hold=0.5); f.wait_frames(100)
      for on in ((0, 1) if not os.environ.get('ONLYON') else (1,)):
            (None if os.environ.get('ONLYON') else bit(on)); f.wait_frames(40); state('diner %d on=%d' % (k, on)); shot('refl_d%d_%d' % (k, on))
  for A in () if os.environ.get('ONLYON') else (199, 201):
    f.write_u32(lt.NEXT_LEVEL, A); t = time.time()
    while time.time() - t < 90 and not (lt.area(f) == A and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000): time.sleep(.5)
    time.sleep(25); state('negotiations %d' % A); shot('refl_n%d' % A)
finally: __import__('killmine').killmine()
