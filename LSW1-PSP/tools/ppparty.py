"""List character objects (player + AI partner etc.): objects whose +0x64 points into the character table.
ppparty.py [seconds interval count] -> prints address, char index and position of each, repeatedly."""
import sys, time, struct, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ppplayer as P


def objs():
    M = P.mem(0x9c00000, 0x400000); out = []
    for i in range(0, len(M) - 4, 4):
        v = struct.unpack_from('<I', M, i)[0]
        if P.TAB <= v < P.TAB + 240 * 0x48 and (v - P.TAB) % 0x48 == 0 and i >= 0x64:
            o = 0x9c00000 + i - 0x64
            x, y, z = struct.unpack_from('<3f', M, i - 0x64 + 0x6c)
            if all(abs(q) < 1000 for q in (x, y, z)) and (x, y, z) != (0, 0, 0): out.append((o, (v - P.TAB) // 0x48))
    return out


if __name__ == '__main__':
    iv = float(sys.argv[1]) if len(sys.argv) > 1 else 0; n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    L = objs()
    for k in range(n):
        print(' | '.join('%x c%d %s' % (o, c, [round(q, 2) for q in struct.unpack('<3f', P.mem(o + 0x6c, 12))]) for o, c in L), flush=True)
        if iv: time.sleep(iv)
