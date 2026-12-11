r"""Dump the current area's door records (area+0x1c0, count +0x1c4, 0xa0 each). ~60 s."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); sys.argv = sys.argv[:1]
import route as R
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(60)
    a = f.read_u32(R.CUR_AREA); lst = f.read_u32(a + 0x1c0); n = f.read_u32(a + 0x1c4)
    print('area', f.read_u32(a + 0x11c), 'doors', n)
    raw = f.read(lst, n * 0xa0)
    for i in range(n):
        d = raw[i * 0xa0:(i + 1) * 0xa0]; nm = d[:0x40].split(b'\0')[0].decode('latin-1')
        c = struct.unpack_from('<3f', d, 0x64); r = struct.unpack_from('<f', d, 0x70)[0]; nv = struct.unpack_from('<3f', d, 0x74)
        tgt = struct.unpack_from('<h', d, 0x80)[0]
        if 'bridge' in nm or i < 4 or 'arch_in9' in nm or 'arch_out9' in nm:
            print(i, nm, 'c', [round(v, 2) for v in c], 'r', round(r, 2), 'n', [round(v, 2) for v in nv], 'tgt', tgt, 'b82..8f', d[0x82:0x90].hex(), 'a0 player20c', hex(f.read_u32(f.player() + 0x20c)))
finally:
    f.kill()
