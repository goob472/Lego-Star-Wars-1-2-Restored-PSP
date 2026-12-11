"""diagnostic: warp to an area (optionally free play) and print the +0x20 flags of named animated objects over time,
plus area / NEXT_LEVEL. usage: diag_specials.py area [fp] name..."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
args = sys.argv[1:]; area = args.pop(0); fp = bool(args and args[0] == 'fp')
if fp: args.pop(0)
f = C.start()
aid = C.AREA[area]['id']
if fp: f.write_u32(C.FREEPLAY, 1)
f.write_u32(lt.NEXT_LEVEL, aid)
t0 = time.time()
while time.time() - t0 < 120:
    a = lt.area(f)
    print('t=%3d area %s next %x' % (time.time() - t0, a, f.read_u32(lt.NEXT_LEVEL)), flush=True)
    if a == aid: break
    time.sleep(3)
for i in range(int(os.environ.get("DIAG_N", "8"))):
    out = []
    for n in args:
        e = C.special(f, n)
        out.append('%s=%s' % (n, '%04x' % (f.read_u32(e + 0x20) & 0xffff) if e else None))
    print('t=%d area %d next %x %s' % (i * 2, lt.area(f), f.read_u32(lt.NEXT_LEVEL), ' '.join(out)), flush=True)
    time.sleep(2)
__import__('killmine').killmine()
