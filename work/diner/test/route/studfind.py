r"""Load Game (100% save) -> hub: read the HUD counter (char+0x744) and find every u32 in RAM equal to it."""
import os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); sys.argv = sys.argv[:1]
import route as R
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=120); f.press("cross"); f.wait_frames(240); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn")
    f.wait_frames(150)
    ps = [f.read_u32(0x2498dc), f.read_u32(0x2498e0)]
    vals = [f.read_u32(f.read_u32(p + 0x744)) if p else None for p in ps]
    print('area', R.area(f), 'counters', vals, 'carry', f.read_u32(0x3707d0), f.read_u32(0x3707d4), 'totals383880', f.read_u32(0x383880), f.read_u32(0x383884), flush=True)
    f.shot(os.path.join(R.ROOT, 'work/diner/test/route/studfind_hub.png'))
    v = vals[0]
    if v:
        hits = []
        for base in range(0x08800000, 0x0a000000, 0x40000):
            b = f.read(base, 0x40000)
            i = b.find(struct.pack('<I', v))
            while i >= 0:
                if i % 4 == 0: hits.append(hex(base + i - 0x08804000))
                i = b.find(struct.pack('<I', v), i + 1)
        print('u32 == counter at (ghidra addr):', hits[:40], flush=True)
finally:
    f.kill()
