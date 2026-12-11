import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; f.write_u32(lt.NEXT_LEVEL, 268); t0 = time.time()
while time.time() - t0 < 110 and not (lt.area(f) == 268 and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
time.sleep(3); s16 = lambda v: (v + 0x8000 & 0xffff) - 0x8000
tx = lambda ev: f.ws.send('{"event":"%s","ticket":"%s"}' % (ev, ev))
import json
def rx(ev):
    while json.loads(f.ws.recv()).get('event') != ev: pass
for k in range(60):
    p = U(0x2498dc); tx('cpu.stepping'); rx('cpu.stepping')
    y = struct.unpack('<H', f.read(p + 0x28a, 2))[0]; sy = struct.unpack('<H', f.read(p + 0x666, 2))[0]; m = struct.unpack('<12f', f.read(p + 0xc8, 48)); seg = f.read(p + 0x641, 1)[0]; v = struct.unpack('<3f', f.read(p + 0x78, 12)); dead = f.read(p + 0x29b, 1)[0]; d = struct.unpack('<f', f.read(p + 0x66c, 4))[0]; sh = struct.unpack('<H', f.read(p + 0x742, 2))[0]
    tx('cpu.resume'); rx('cpu.resume')
    my = int(math.atan2(m[8], m[10]) * 32768 / math.pi); deg = lambda a: round(a * 360 / 65536, 1)
    print('Y path %.0f dead %d hp %d' % (d, dead, f.read(p + 0xf35, 1)[0]), 'yaw-sock', deg(s16(y - sy)), 'model-yaw', deg(s16(my - y)), 'vel-sock', deg(s16(int(math.atan2(v[0], v[2]) * 32768 / math.pi) - sy)), 'cam-sock', deg(s16(sh - sy)), flush=True); time.sleep(.5)
__import__('killmine').killmine()
