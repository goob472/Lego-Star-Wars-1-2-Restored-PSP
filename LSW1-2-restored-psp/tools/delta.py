"""LSWD delta format: rebuild a target file from a source file the user already owns.

A delta only holds COPY instructions (offset/length into the user's source file) and ADD runs (bytes that are new:
our own code, text and small edits).  The installer (installer/js/delta.js) applies it; this module makes and
applies it in Python for the build and for self-checks.

Layout:  b'LSWD' u8 version(1)  varint target_size  ops...  0x00 (END)
  0x01 COPY  varint src_offset  varint length
  0x02 ADD   varint length      bytes
"""
import struct, sys

MAGIC = b'LSWD'
KEY = 8          # minimum match length
STRIDE = 4       # source index stride (matches are extended backward, so any alignment is found)


def _varint(n):
    out = bytearray()
    while True:
        b = n & 0x7f
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _read_varint(d, p):
    n = shift = 0
    while True:
        b = d[p]; p += 1
        n |= (b & 0x7f) << shift
        shift += 7
        if not b & 0x80:
            return n, p


def make(src, dst):
    """Greedy delta of dst against src."""
    src, dst = bytes(src), bytes(dst)
    index = {}
    for o in range(0, len(src) - KEY + 1, STRIDE):
        k = src[o:o + KEY]
        lst = index.get(k)
        if lst is None:
            index[k] = [o]
        elif len(lst) < 16:
            lst.append(o)
    ops = []            # ('C', off, len) / ('A', bytes)
    add = bytearray()
    i, n = 0, len(dst)
    prev_end = -1

    def flush():
        if add:
            ops.append(('A', bytes(add)))
            add.clear()

    while i < n:
        best_off, best_len = -1, 0
        cands = []
        if 0 <= prev_end < len(src):
            cands.append(prev_end)
        # look up every alignment phase so a match that starts between index points is found too
        for ph in range(STRIDE):
            j = i + ph
            if j + KEY <= n:
                for o in index.get(dst[j:j + KEY], ()):
                    if o - ph >= 0:
                        cands.append(o - ph)
        for o in cands:
            L = 0
            m = min(len(src) - o, n - i)
            # fast compare in blocks
            while L < m:
                step = min(4096, m - L)
                if src[o + L:o + L + step] == dst[i + L:i + L + step]:
                    L += step
                    continue
                while L < m and src[o + L] == dst[i + L]:
                    L += 1
                break
            if L > best_len:
                best_off, best_len = o, L
        if best_len >= KEY:
            # extend backward into pending ADD bytes
            back = 0
            while back < len(add) and best_off - back - 1 >= 0 and src[best_off - back - 1] == add[len(add) - back - 1]:
                back += 1
            if back:
                del add[len(add) - back:]
                best_off -= back; i -= back; best_len += back
            flush()
            ops.append(('C', best_off, best_len))
            i += best_len
            prev_end = best_off + best_len
        else:
            add.append(dst[i])
            i += 1
            prev_end = -1 if prev_end < 0 else prev_end + 1
    flush()
    out = bytearray(MAGIC + bytes([1]) + _varint(len(dst)))
    for op in ops:
        if op[0] == 'C':
            out += b'\x01' + _varint(op[1]) + _varint(op[2])
        else:
            out += b'\x02' + _varint(len(op[1])) + op[1]
    out += b'\x00'
    return bytes(out)


def apply(src, delta):
    if delta[:4] != MAGIC or delta[4] != 1:
        raise ValueError('not an LSWD v1 delta')
    size, p = _read_varint(delta, 5)
    out = bytearray()
    while True:
        op = delta[p]; p += 1
        if op == 0:
            break
        if op == 1:
            o, p = _read_varint(delta, p)
            L, p = _read_varint(delta, p)
            if o + L > len(src):
                raise ValueError('copy out of range')
            out += src[o:o + L]
        elif op == 2:
            L, p = _read_varint(delta, p)
            out += delta[p:p + L]; p += L
        else:
            raise ValueError('bad op %d' % op)
    if len(out) != size:
        raise ValueError('size mismatch')
    return bytes(out)


def stats(delta):
    """(copy_bytes, add_bytes, [add runs as bytes])"""
    size, p = _read_varint(delta, 5)
    c = a = 0
    runs = []
    while True:
        op = delta[p]; p += 1
        if op == 0:
            break
        if op == 1:
            _, p = _read_varint(delta, p)
            L, p = _read_varint(delta, p)
            c += L
        else:
            L, p = _read_varint(delta, p)
            runs.append(delta[p:p + L]); a += L; p += L
    return c, a, runs


if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] not in ('make', 'apply'):
        sys.exit('usage: delta.py make SRC DST OUT.lswd | delta.py apply SRC DELTA OUT')
    s = open(sys.argv[2], 'rb').read()
    b = open(sys.argv[3], 'rb').read()
    r = make(s, b) if sys.argv[1] == 'make' else apply(s, b)
    open(sys.argv[4], 'wb').write(r)
