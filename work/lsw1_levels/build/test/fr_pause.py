"""Free roam on (the mod's own fr_diner_enter called on the game thread) -> Diner -> Mos Eisley A -> pause -> Dexter's Diner -> Diner."""
import os, sys, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000; FR = 0x66580; MOS = int(sys.argv[1]); f = C.start(); f.ws.settimeout(20)
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
def tx(ev, **p): f.ws.send(json.dumps(dict(p, event=ev, ticket=ev)))
def rx(ev):
    while True:
        m = json.loads(f.ws.recv())
        if m.get('event') == ev: return m
def req(ev, **p): tx(ev, **p); return rx(ev)
def regs(): c = req('cpu.getAllRegs')['categories'][0]; return dict(zip(c['registerNames'], c['uintValues']))
def setr(n, v): req('cpu.setReg', name=n, value=v)
def wait(a, s=90):
    t0 = time.time()
    while time.time() - t0 < s:
        if lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: return True
        time.sleep(.4)
    return False
req('cpu.breakpoint.add', address=B + FR, enabled=True); rx('cpu.stepping'); R = regs(); req('cpu.breakpoint.remove', address=B + FR)
RET = R['ra']; req('cpu.breakpoint.add', address=RET, enabled=True); setr('pc', B + S['fr_diner_enter']); tx('cpu.resume'); rx('cpu.stepping'); Q = regs(); req('cpu.breakpoint.remove', address=RET)
for n, v in R.items():
    if n not in ('zero', 'pc') and Q.get(n) != v: setr(n, v)
setr('pc', B + FR); tx('cpu.resume'); rx('cpu.resume'); f.crashed = None
print('F diner', wait(59), 'free roam', f.read_u32(S['fr_active']), flush=True); time.sleep(4)
f.write_u32(lt.NEXT_LEVEL, MOS); print('F mos eisley', wait(MOS), 'free roam', f.read_u32(S['fr_active']), flush=True); time.sleep(6)
idx = 1 << 31
for k in range(6):
    cut = C.cut_names(f); f.press('start'); f.wait_frames(60); idx = f.read_u32(S['lsw1_pd_index']); print('F try', k, 'cuts', cut, 'depth', f.menu_depth(), 'entry', idx, flush=True)
    if idx < 100: break
    time.sleep(5)
print('F pause depth', f.menu_depth(), 'entry', idx, flush=True)
if idx < 100:
    for _ in range(idx): f.press('down'); f.wait_frames(15)
    f.press('cross'); time.sleep(1); r = wait(59); time.sleep(5); print('F RESULT', 'PASS' if r and lt.area(f) == 59 and f.player() > 0x08800000 else 'FAIL', lt.area(f), hex(f.player()), flush=True)
__import__('killmine').killmine()
