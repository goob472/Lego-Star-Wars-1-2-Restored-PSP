import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_level_end as C, wincap
lt = C.lt; f = C.start(); f.write_u32(lt.NEXT_LEVEL, 199); t0 = time.time(); time.sleep(20)
print([n for n in dir(wincap) if not n.startswith('_')])
fn = getattr(wincap, 'grab', None) or getattr(wincap, 'capture', None) or getattr(wincap, 'cap', None)
try: print(fn(sys.argv[1]))
except Exception as e: print('capture', e); os.system('"%s" "%s" "%s"' % (sys.executable, wincap.__file__, sys.argv[1]))
f.press('start'); time.sleep(1.5); f.press('cross'); t = time.time()
while time.time() - t < 45 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(.2)
print('after a button press at 20 s the level started in %.1f s' % (time.time() - t))
__import__('killmine').killmine()
