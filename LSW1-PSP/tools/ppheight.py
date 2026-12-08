"""Collision height probe: drop the player at grid points and record the landing height.
ppheight.py x0 x1 z0 z1 step [drop_y] -> prints a height grid (rows = z, cols = x); '.' = floor (<0.05)."""
import sys, time, struct
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppplayer as P

x0, x1, z0, z1, st = map(float, sys.argv[1:6]); dy = float(sys.argv[6]) if len(sys.argv) > 6 else 1.2
o = P.player()
xs = [x0 + i * st for i in range(int(round((x1 - x0) / st)) + 1)]
zs = [z0 + i * st for i in range(int(round((z1 - z0) / st)) + 1)]
print('      ' + ' '.join('%5.1f' % x for x in xs))
for z in zs:
    row = []
    for x in xs:
        p = struct.pack('<3f', x, dy, z)
        for off in (0x6c, 0x90, 0x9c, 0xa8): P.write(o + off, p)
        time.sleep(0.9)
        X, Y, Z = struct.unpack('<3f', P.mem(o + 0x6c, 12))
        moved = abs(X - x) + abs(Z - z) > 0.15
        row.append(('  .  ' if Y < 0.05 else '%5.2f' % Y) + ('*' if moved else ' ')[:1] if False else (('    .' if Y < 0.05 else '%5.2f' % Y) + ('*' if moved else ' ')))
    print('%5.1f ' % z + ''.join(row), flush=True)
