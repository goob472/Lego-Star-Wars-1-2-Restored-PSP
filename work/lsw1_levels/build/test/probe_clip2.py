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
f.write(S['R'] + 4, struct.pack('<f', 1000.0)); time.sleep(0.9)
def wait_bp(addr, secs=5):
    f.pausing = True; f.call('cpu.breakpoint.add', address=addr, enabled=True, log=False); f.ws.settimeout(1); t0 = time.time(); hit = False
    while time.time() - t0 < secs:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') == 'cpu.stepping': hit = True; break
    f.ws.settimeout(10); f.call('cpu.breakpoint.remove', address=addr); return hit
def regs():
    r = f.call('cpu.getAllRegs')['categories'][0]; return dict(zip(r['registerNames'], r['uintValues']))
for k in range(3):
    if not wait_bp(B + 0x3e51c): print('no hit'); break
    R = regs(); mesh = R['a1']; cur0 = f.read_u32(f.read_u32(0x25d934)) if f.read_u32(0x25d934) > B else 0
    print('death', f.read(S['g_death_st'], 1)[0], 'args', {k_: hex(R[k_]) for k_ in ('a0', 'a1', 'a2', 'a3', 't0', 't1', 'ra')}, 'cursor', hex(cur0))
    for nm in ('a1', 'a3'):
        p = R[nm]
        if B <= p < 0x0c000000: print('  ', nm, [hex(x) for x in struct.unpack('<16I', f.read(p, 64))])
    hdr = None
    ra = R['ra']; f._send('cpu.resume', {})
    if not wait_bp(ra): print('no return'); break
    cur1 = f.read_u32(f.read_u32(0x25d934)); print('  cursor after', hex(cur1), 'wrote', cur1 - cur0)
    if 0 < cur1 - cur0 < 0x4000:
        w = struct.unpack('<%dI' % ((cur1 - cur0) // 4), f.read(cur0, cur1 - cur0))
        cmds = [x for x in w if (x >> 24) in (0x04, 0x01, 0x10, 0x12, 0x1d, 0x0b, 0x48, 0x08, 0x0a)]
        print('  GE-looking words', len(w), [hex(x) for x in w[:40]])
    f._send('cpu.resume', {})
__import__('killmine').killmine()
