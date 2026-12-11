"""Guard-band clipper check: load an area, optionally trigger the out-of-time cut, window-capture, read marks.
usage: check_clip.py <area> <outprefix> [cut]"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C, wincap
lt = C.lt
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(R, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
area, pre = sys.argv[1], sys.argv[2]
f = C.start(); aid = C.AREA[area]['id']; f.write_u32(lt.NEXT_LEVEL, aid); print('reached', lt.wait_area(f, aid, 150, presses_max=0))
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
def marks(tag):
    hw, sz = f.read_u32(0x262868 - 0x55cc), f.read_u32(0x262868 - 0x7a8c)
    m = struct.unpack('<16f', f.read(0x2dbda0, 64))
    print(tag, 'area', lt.area(f), 'stream high-water %#x of %#x' % (hw, sz), 'cam', [round(x, 1) for x in m[12:15]], flush=True)
time.sleep(6); marks('start'); wincap.grab(pre + '_start.png', 0.5)
if len(sys.argv) > 3:
    f.write(S['R'] + 4, struct.pack('<f', 1000.0)); n = 0; t0 = time.time()
    while time.time() - t0 < 30 and n < 5:
        if f.read(S['g_death_st'], 1)[0]:
            time.sleep(0.25); wincap.grab(pre + '_cut%d.png' % n, 0.5); marks('cut%d' % n); n += 1
        else: time.sleep(0.05)
    time.sleep(4); marks('after'); wincap.grab(pre + '_after.png', 0.5)
print('alive', lt.area(f) == aid)
