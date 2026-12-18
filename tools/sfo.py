"""Read / edit PSP PARAM.SFO files.

  python sfo.py show FILE
  python sfo.py setint IN OUT KEY VALUE     (adds or updates an int32 key, keeps keys sorted)
  python sfo.py setstr IN OUT KEY TEXT      (updates a UTF-8 string key; its max length stays, the text must fit)

The file is rebuilt from scratch: header, sorted index, key table (4-byte aligned), data table
(each entry keeps its max length). Re-parse after writing to check it round-trips.
"""
import struct, sys


def parse(b):
    magic, ver, ktab, dtab, n = struct.unpack_from("<4sIIII", b, 0)
    assert magic == b"\0PSF", "not an SFO"
    out = []
    for i in range(n):
        koff, fmt, ln, mx, doff = struct.unpack_from("<HHIII", b, 0x14 + i * 16)
        key = b[ktab + koff:b.index(b"\0", ktab + koff)].decode()
        raw = b[dtab + doff:dtab + doff + mx]
        out.append([key, fmt, ln, mx, raw])
    return ver, out


def build(ver, entries):
    entries = sorted(entries, key=lambda e: e[0])
    n = len(entries)
    keys = b""
    koffs = []
    for e in entries:
        koffs.append(len(keys)); keys += e[0].encode() + b"\0"
    keys += b"\0" * (-len(keys) % 4)
    ktab = 0x14 + n * 16
    dtab = ktab + len(keys)
    idx = b""; data = b""
    for e, ko in zip(entries, koffs):
        key, fmt, ln, mx, raw = e
        raw = raw[:mx] + b"\0" * (mx - len(raw))
        idx += struct.pack("<HHIII", ko, fmt, ln, mx, len(data))
        data += raw
    return struct.pack("<4sIIII", b"\0PSF", ver, ktab, dtab, n) + idx + keys + data


def show(path):
    ver, es = parse(open(path, "rb").read())
    for key, fmt, ln, mx, raw in es:
        v = struct.unpack("<I", raw[:4])[0] if fmt == 0x0404 else raw[:ln].rstrip(b"\0").decode("utf-8", "replace")
        print(f"{key:16} fmt={fmt:#06x} len={ln:<3} max={mx:<3} {v!r}")


def set_str(b, key, text):
    """b with string key `key` = text (format 0x0204, length = UTF-8 bytes + NUL, max length kept)"""
    ver, es = parse(b)
    v = text.encode("utf-8") + b"\0"
    hit = [e for e in es if e[0] == key]
    if len(hit) != 1 or hit[0][1] != 0x0204: raise ValueError("%s: not one string key" % key)
    if len(v) > hit[0][3]: raise ValueError("%s: %d bytes, max %d" % (key, len(v), hit[0][3]))
    hit[0][2], hit[0][4] = len(v), v
    out = build(ver, es)
    if [e[0] for e in parse(out)[1]] != sorted(e[0] for e in es): raise ValueError("index not sorted")
    return out


def main():
    cmd = sys.argv[1]
    if cmd == "show":
        show(sys.argv[2]); return
    if cmd == "setint":
        src, dst, key, val = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5], 0)
        ver, es = parse(open(src, "rb").read())
        es = [e for e in es if e[0] != key] + [[key, 0x0404, 4, 4, struct.pack("<I", val)]]
        out = build(ver, es)
        ver2, es2 = parse(out)
        assert sorted(e[0] for e in es2) == [e[0] for e in es2], "index not sorted"
        assert [e[0] for e in es2] == sorted(e[0] for e in es)
        open(dst, "wb").write(out)
        print(f"wrote {dst} ({len(out)} bytes, {len(es2)} keys)")
        show(dst)
    if cmd == "setstr":
        src, dst, key, text = sys.argv[2:6]
        out = set_str(open(src, "rb").read(), key, text)
        open(dst, "wb").write(out)
        print(f"wrote {dst} ({len(out)} bytes)")
        show(dst)


if __name__ == "__main__":
    main()
