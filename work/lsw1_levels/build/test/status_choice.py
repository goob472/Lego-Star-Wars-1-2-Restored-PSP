"""After an LSW1 ending pick a status-menu option. env CASE (check_level_end case), CHOICE 0/1. Memory only."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; case = os.environ.get('CASE', 'retake_g'); choice = int(os.environ.get('CHOICE', '1'))
ok = C.run(case, C.CASES[case]); f = lt.attach(); sa = lt.area(f)
def st(): return dict(area=lt.area(f), nl=hex(f.read_u32(lt.NEXT_LEVEL)), cur=f.read_u32(0x25d768), pick=f.read(0x253b2e, 1)[0], two=f.read(0x253b26, 1)[0], lvl=f.read_u32(0x25c444))
res = 'INCONCLUSIVE'
try:
    t0 = time.time(); left = False
    while time.time() - t0 < 90 and not left:
        time.sleep(3)
        if choice == 1 and f.read_u32(0x25d768) == 0: f.press('down'); time.sleep(0.5)
        if choice == 0 or f.read_u32(0x25d768) == 1: f.press('cross')
        time.sleep(1); s = st(); left = s['area'] != sa or s['nl'] != '0xffffffff'
    print('left status', left, st(), flush=True)
    t0 = time.time()
    while time.time() - t0 < 90:
        s = st()
        if s['nl'] == '0xffffffff' and s['area'] not in (sa, 0, 0xffffffff): break
        time.sleep(1)
    print('arrived', st(), 'after %.0f s' % (time.time() - t0), flush=True)
    time.sleep(8); s = st(); print('later', s, flush=True)
    res = 'PASS' if s['nl'] == '0xffffffff' and s['area'] not in (sa, 0, 0xffffffff) else 'FAIL'
except Exception as e:
    res = 'FAIL'; print('EXC', str(e)[:200], flush=True)
    try:
        r = f.call('cpu.getAllRegs')['categories'][0]; R = dict(zip(r['registerNames'], r['uintValues']))
        print({k: hex(v) + (' (%#x)' % (v - B) if B <= v < B + 0x500000 else '') for k, v in R.items() if k in ('pc', 'ra', 'a0', 'a1', 'v0', 's0', 'sp')})
    except Exception as e2: print('regs err', str(e2)[:150])
print('RESULT', case, 'choice', choice, res)
__import__('killmine').killmine()
