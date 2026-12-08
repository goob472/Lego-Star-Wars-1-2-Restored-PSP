"""LSW1 (PS2 ELF) character table: 0x60-byte records {+4 folder*, +8 name*, ...}. -> list of (folder, name)."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(__file__))
import lsw1_levels as L
B = L.B
SZ = 0x60


def table():
    o = L.v2o(0x35ecd4) - 8      # record of TC14 (+4 folder*, +8 name*)
    def ok(o):
        return L.cstr(struct.unpack_from('<I', B, o + 4)[0]) and L.cstr(struct.unpack_from('<I', B, o + 8)[0])
    while ok(o - SZ): o -= SZ
    out = []
    while ok(o):
        out.append((L.cstr(struct.unpack_from('<I', B, o + 4)[0]), L.cstr(struct.unpack_from('<I', B, o + 8)[0])))
        o += SZ
    return out


if __name__ == '__main__':
    for i, t in enumerate(table()): print(i, t)
