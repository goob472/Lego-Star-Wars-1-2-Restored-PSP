import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; B = 0x08804000
R_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(R_, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
time.sleep(5)
print('clip switch 0x25adb8 =', f.read_u32(0x25adb8), flush=True)
def count(addr, secs, maxn=30):
    f.pausing = True; f.call('cpu.breakpoint.add', address=B + addr, enabled=True, log=False)
    n = 0; t0 = time.time(); regs = []; f.ws.settimeout(1)
    while time.time() - t0 < secs and n < maxn:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') == 'cpu.stepping':
            f.ws.settimeout(10)
            if n < 3:
                r = f.call('cpu.getAllRegs')['categories'][0]; R = dict(zip(r['registerNames'], r['uintValues'])); regs.append({k: hex(R[k]) for k in ('a0', 'a1', 'a2', 'a3', 'ra')})
            n += 1; f._send('cpu.resume', {}); f.ws.settimeout(1)
    f.ws.settimeout(10); f.call('cpu.breakpoint.remove', address=B + addr); f._send('cpu.resume', {})
    return n, regs
n, regs = count(0x3404c, 3); print('0x3404c hits', n, regs, flush=True)
if regs:
    scene = int(regs[0]['a1'], 16) if int(regs[0]['a1'], 16) > B else int(regs[0]['a0'], 16)
for a in (0x3ed4c, 0x3ea24, 0x3d8c4, 0x3e51c): print(hex(a), 'hits in 3s', count(a, 3), flush=True)
f.write(S['R'] + 4, struct.pack('<f', 1000.0)); time.sleep(0.7)
print('cut: death', f.read(S['g_death_st'], 1)[0], '0x3ed4c', count(0x3ed4c, 1.0), flush=True)
__import__('killmine').killmine()
