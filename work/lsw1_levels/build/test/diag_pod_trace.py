"""Sample state every 0.1 s in PodRace_B until the emulator stops answering; print the last samples."""
import os, sys, time, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
f = C.start(); aid = C.AREA[os.environ.get('POD_AREA', 'podrace_b')]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0), flush=True)
hist = collections.deque(maxlen=12); t0 = time.time()
R = S['R']
try:
    while time.time() - t0 < 90:
        st = f.call('cpu.status')
        el = struct.unpack('<f', f.read(R + 4, 4))[0]
        p1 = f.read_u32(0x2498dc); pos = struct.unpack('<3f', f.read(p1 + 0x6c, 12)) if p1 else None
        pods = []
        for i in range(8):
            b = R + 0x20 + i * 0x9c
            if f.read_u32(b + 0x94): pods.append(tuple(round(x, 1) for x in struct.unpack('<3f', f.read(b + 0x30, 12))) + (round(struct.unpack('<f', f.read(b + 0x84, 4))[0], 3),))
        p2 = f.read_u32(0x2498e0)
        import math as _m
        mtx = struct.unpack('<12f', f.read(p1 + 0xc8, 48)) if p1 else ()
        cam = struct.unpack('<16f', f.read(0x2dbda0, 64))
        bad = [round(v, 2) for v in mtx + cam if not _m.isfinite(v) or abs(v) > 1e5]
        extra = ' p1mtx=%s cam_t=%s bad=%s yaw=%d' % ([round(v, 2) for v in mtx[:9]], [round(v, 1) for v in cam[12:15]], bad[:6], f.read_u32(S['g_pl'] + 8) & 0xffff)
        hist.append('t=%.1f pc=%x el=%.2f rem=%.2f sc=%.3f death=%d dead1=%d spd1=%.3f sock1=%.2f p1=%s p2=%s cut=%x npods=%d' % (time.time() - t0, st.get('pc', 0), el,
                    struct.unpack('<f', f.read(R + 8, 4))[0], struct.unpack('<f', f.read(S['g_race_scale'], 4))[0],
                    f.read_u32(S['g_death_st']), f.read(p1 + 0x29b, 1)[0] if p1 else -1,
                    struct.unpack('<f', f.read(p1 + 0xd08, 4))[0] if p1 else 0, struct.unpack('<f', f.read(p1 + 0x66c, 4))[0] if p1 else 0,
                    tuple(round(x, 1) for x in pos) if pos else None,
                    tuple(round(x, 1) for x in struct.unpack('<3f', f.read(p2 + 0x6c, 12))) if p2 else None,
                    f.read_u32(0x25dec8), len(pods)) + extra)
        time.sleep(0.1)
except Exception as e:
    print('STOPPED:', type(e).__name__, e)
print('\n'.join(hist))
__import__('killmine').killmine()
