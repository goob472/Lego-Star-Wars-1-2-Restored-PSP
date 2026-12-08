"""ppmove.py <obj_hex> x y z : teleport any character object (see ppparty.py)."""
import sys, struct, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppplayer as P
o = int(sys.argv[1], 16); p = struct.pack('<3f', *map(float, sys.argv[2:5]))
for off in (0x6c, 0x90, 0x9c, 0xa8): P.write(o + off, p)
print(hex(o), struct.unpack('<3f', P.mem(o + 0x6c, 12)))
