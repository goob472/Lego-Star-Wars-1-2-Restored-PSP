"""Reproduce: status menu after an LSW1 ending, pick option 1 (Dexter's Diner). Reports the crash pc / regs."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000
ok = C.run(os.environ.get('CASE', 'retake_g'), C.CASES[os.environ.get('CASE', 'retake_g')]); f = lt.attach()
def st(): return dict(area=lt.area(f), nl=hex(f.read_u32(lt.NEXT_LEVEL)), cur=f.read_u32(0x25d768), pick=f.read(0x253b2e, 1)[0], two=f.read(0x253b26, 1)[0])
try:
    for k in range(8):
        time.sleep(5); f.press('cross'); time.sleep(1); print('press', k, st(), flush=True)
        if f.read_u32(0x25c854) == 0x3e000000 or k >= 5: break
    time.sleep(3)
    if os.environ.get('CHOICE', '1') == '1': f.press('down'); time.sleep(1); print('down', st(), flush=True)
    f.press('cross'); print('confirm sent', flush=True)
    for k in range(40):
        time.sleep(1); print(k, st(), flush=True)
        if lt.area(f) == 59: print('REACHED DINER'); break
        if lt.area(f) not in (240, 286, 0, 0xffffffff) and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff: print('REACHED AREA', lt.area(f), 'level', f.read_u32(0x25c444)); time.sleep(8); print('still alive', st()); break
except Exception as e:
    print('EXC', str(e)[:200], flush=True)
    try:
        r = f.call('cpu.getAllRegs')['categories'][0]; R = dict(zip(r['registerNames'], r['uintValues']))
        print({k: hex(v) + (' (%#x)' % (v - B) if B <= v < B + 0x500000 else '') for k, v in R.items() if k in ('pc', 'ra', 'a0', 'a1', 'a2', 'a3', 'v0', 'v1', 's0', 's1', 's2', 'sp', 't9')})
        sp = R['sp']; w = struct.unpack('<64I', f.read(sp, 256)); print('stack code', [hex(x - B) for x in w if B + 0x1000 < x < B + 0x500000])
    except Exception as e2: print('regs err', str(e2)[:150])
__import__('killmine').killmine()
