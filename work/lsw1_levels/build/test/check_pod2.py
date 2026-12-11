"""Podrace phase-2 memory test (port_podrace.md 8.5 items 1, 6, 10, 12, 13). No presses."""
import os, sys, time, struct, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
area_name = sys.argv[1] if len(sys.argv) > 1 else 'podrace_b'; secs = float(sys.argv[2]) if len(sys.argv) > 2 else 40
f = C.start(); aid = C.AREA[area_name]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0))
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
R = S['R']; SL = 0x9c
def fl(a): return struct.unpack('<f', f.read(a, 4))[0]
def v3(a): return struct.unpack('<3f', f.read(a, 12))
p1 = f.read_u32(0x2498dc); p2 = f.read_u32(0x2498e0)
print('P1 %x P2 %x  vthings 0x25c080=%x pool %x/%x' % (p1, p2, f.read_u32(0x25c080), f.read_u32(0x25c0a4), f.read_u32(0x25c0a8)))
last = {}; moved = {}; drift = 0.0; seen_act = set(); p1start = v3(p1 + 0x6c) if p1 else None; gaps = []
t0 = time.time(); k = 0
while time.time() - t0 < secs:
    cd, el = fl(R), fl(R + 4)
    for i in range(16):
        b = R + 0x20 + i * SL
        if not f.read_u32(b + 0x94): continue
        seen_act.add(i); pos = v3(b + 0x30); chr_ = f.read_u32(b + 0x90)
        if chr_ > 0x08800000:
            cp = v3(chr_ + 0x6c); drift = max(drift, math.dist(cp, pos))
        if i in last: moved[i] = moved.get(i, 0) + math.dist(last[i], pos)
        last[i] = pos
    if p1 and p2:
        gaps.append(math.dist(v3(p1 + 0x6c), v3(p2 + 0x6c)))
    if k % 10 == 0:
        print('t=%4.1f countdown %.2f elapsed %.2f area %d hud_lap %d lap_scene %x yaw0 %d act %s' % (time.time() - t0, cd, el, lt.area(f),
              f.read_u32(S['g_hud_lap']), f.read_u32(S['g_lap_scene']), f.read_u32(S['g_pl'] + 8) & 0xffff, sorted(seen_act)), flush=True)
        if p1: print('   P1 pos %s vel %s sock seg %d frac %.3f' % (tuple(round(x, 2) for x in v3(p1 + 0x6c)), tuple(round(x, 2) for x in v3(p1 + 0x78)),
              struct.unpack('<h', f.read(p1 + 0x642, 2))[0], fl(p1 + 0x644)), flush=True)
    k += 1; time.sleep(0.5)
print('rival movement per slot', {i: round(m, 1) for i, m in moved.items()})
print('max char-vs-slot drift %.3f' % drift)
if p1start: print('P1 moved %.1f' % math.dist(p1start, v3(p1 + 0x6c)))
if gaps: print('P1-P2 gap first %.2f last %.2f min %.2f' % (gaps[0], gaps[-1], min(gaps)))
print('area at end', lt.area(f))
__import__('killmine').killmine()
