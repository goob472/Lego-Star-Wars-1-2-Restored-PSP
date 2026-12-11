import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; F = lambda a: struct.unpack('<f', f.read(a, 4))[0]
f.write_u32(lt.NEXT_LEVEL, 224); lt.wait_area(f, 224, 150, presses_max=0)
def line(tag):
    p = U(0x2498dc)
    print('L', tag, 'el %.1f' % F(S['R'] + 4), 'lap/seg', U(S['l1pod_lap']), U(S['l1pod_seg']), 'laptime %.0f' % F(S['R'] + 0xc) , 'pods', [i for i in range(16) if U(S['R'] + 0x20 + i * 0x9c + 0x94)], 'chr', sum(1 for i in range(16) if U(S['R'] + 0x20 + i * 0x9c + 0x90)), 'death', f.read(S['g_death_st'], 1)[0], 'p1 z %.0f' % (F(p + 0x74) if p > 0x08800000 else 0), 'R', f.read(S['R'], 32).hex(), flush=True)
t0 = time.time()
def st():
    a = U(lt.CUR_AREA); b = U(0x25c2f8)
    return ('bits %x' % b, 'req', U(0x25c2f4), 'death', f.read(S['g_death_st'], 1)[0], 'nlevel', U(a + 0x270), 'lvl', f.read(a + 0x274, 0x24).hex(), 'act', sum(1 for i in range(16) if U(S['R'] + 0x20 + i * 0x9c + 0x94)), 'el %.1f' % F(S['R'] + 4), 'dbg start/init/bits/calls_at_init/calls/first/valid', [hex(U(S['l1pod_dbg'] + 4 * k)) for k in range(7)])
while F(S['R'] + 4) < 3 and time.time() - t0 < 100: time.sleep(.1)
print('L first', st(), flush=True)
f.write(S['R'] + 4, struct.pack('<f', 1000.0)); t0 = time.time(); last = None
while time.time() - t0 < 45:
    time.sleep(.2)
    try: x = st()
    except Exception as e: print('L exc', e, flush=True); continue
    k = (x[5], x[-1][1], x[11])
    if k != last: print('L %.2f' % (time.time() - t0), x, flush=True); last = k
__import__('killmine').killmine()
