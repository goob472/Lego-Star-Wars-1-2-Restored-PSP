"""PodRace_B: drive (no presses) until the hang; print the exception event, registers, P1 pos / sock."""
import os, sys, time, struct, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start(); aid = C.AREA['podrace_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.25)
print('hub rs cap %x hw %x' % (f.read_u32(0x25ade0), f.read_u32(0x25d29c)))
LOGS = []
_n = f._note
def _note(m):
    if m.get('event') == 'log': LOGS.append('%s %s' % (m.get('channel', ''), m.get('message', '').rstrip()))
    _n(m)
f._note = _note
p1 = f.read_u32(0x2498dc); last = None; t0 = time.time()
try:
    while time.time() - t0 < 120:
        p = struct.unpack('<3f', f.read(p1 + 0x6c, 12)); seg = struct.unpack('<h', f.read(p1 + 0x642, 2))[0]
        last = (round(time.time() - t0, 1), tuple(round(x, 1) for x in p), seg, 'dead %d hp %d death_st %d failed %d restart %d hint %d wall %d' % (f.read(p1 + 0x29b, 1)[0], f.read(p1 + 0x2a8, 1)[0], f.read(0x41b5c0, 1)[0], f.read(0x41b5b0, 1)[0], f.read(0x41aad8, 1)[0], f.read(0x41b5c4, 1)[0], f.read(p1 + 0xf2e, 1)[0]))
        print(last, flush=True)
        time.sleep(0.25)
    print('no hang in 120 s; last', last)
except Exception as e:
    print('HANG after', last, 'err', str(e)[:80])
    f.ws.settimeout(5)
    for ev in f.events[-8:]: print('event', json.dumps(ev)[:600])
    print('crashed', f.crashed)
    print('LOG TAIL'); print(chr(10).join(LOGS[-40:]))
    for c in ('cpu.status', 'cpu.getAllRegs'):
        try: print(c, json.dumps(f.call(c))[:3000])
        except Exception as e2: print(c, 'ERR', e2)
__import__('killmine').killmine()
