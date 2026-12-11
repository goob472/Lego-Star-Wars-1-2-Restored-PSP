import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
def scan(tag, lo=0x09800000, hi=0x0a000000, step=0x10000):
    out = []
    for a in range(lo, hi, step):
        try: blk = f.read(a, step)
        except Exception as e: out.append((hex(a), 'ERR')); continue
        nz = sum(1 for i in range(0, step, 64) if blk[i:i+64].strip(b'\x00'))
        out.append((hex(a), nz))
    print(tag, ' '.join('%s:%d' % x if isinstance(x[1], int) else '%s:%s' % x for x in out), flush=True)
print('hub cur %x end %x' % (f.read_u32(0x25c0a4), f.read_u32(0x25c0a8)))
scan('hub')
try: print('modules', str(f.call('hle.module.list'))[:1500])
except Exception as e: print('modlist err', e)
aid = C.AREA['podrace_a']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
f.wait_frames(60)
print('pod cur %x end %x' % (f.read_u32(0x25c0a4), f.read_u32(0x25c0a8)))
scan('pod')
__import__('killmine').killmine()
