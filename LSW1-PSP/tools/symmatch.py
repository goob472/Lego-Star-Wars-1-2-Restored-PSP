"""Carry function names from a symbol-carrying MIPS ELF onto a stripped one (same engine family).

symmatch.py <named.elf> <stripped.elf> [out.json]
Each named function's instructions are normalised (jump targets and 16-bit immediates of address-forming ops
masked, so only opcodes/registers/branch shapes count) and looked up in the stripped .text at every word.
A name is kept only when its normalised body (>= MIN words) occurs exactly once in both files."""
import json, struct, sys, collections

MIN = 12


def load(path):
    b = open(path, 'rb').read()
    shoff = struct.unpack_from('<I', b, 0x20)[0]; es, n, si = struct.unpack_from('<HHH', b, 0x2e)
    sh = [struct.unpack_from('<10I', b, shoff + i * es) for i in range(n)]
    st = sh[si]; S = b[st[4]:st[4] + st[5]]
    nm = lambda o: S[o:S.index(b'\0', o)].decode()
    secs = {nm(s[0]): s for s in sh}
    t = secs['.text']; text = b[t[4]:t[4] + t[5]]
    syms = []
    if '.symtab' in secs:
        sy = secs['.symtab']; strt = sh[sy[6]]; T = b[strt[4]:strt[4] + strt[5]]
        for i in range(sy[5] // 16):
            o, v, sz, info, oth, shn = struct.unpack_from('<IIIBBH', b, sy[4] + i * 16)
            if o and info & 15 == 2 and sz >= 4 * MIN:
                syms.append((T[o:T.index(b'\0', o)].decode('latin1'), v, sz))
    return t[3], text, syms


def norm(w):
    op = w >> 26
    if op in (2, 3): return op << 26                       # j / jal: target
    if op in (8, 9, 10, 11, 12, 13, 14, 15) or op >= 0x20 or op in (0x19, 0x1e, 0x1f):
        return w & 0xffff0000                             # immediates (addresses, offsets, constants)
    return w


def words(text):
    return [norm(w) for w in struct.unpack('<%dI' % (len(text) // 4), text[:len(text) // 4 * 4])]


def main(a, b, out=None):
    abase, atext, syms = load(a); bbase, btext, _ = load(b)
    A, B = words(atext), words(btext)
    K = MIN
    idx = collections.defaultdict(list)
    for i in range(len(B) - K): idx[tuple(B[i:i + K])].append(i)
    acnt = collections.Counter(tuple(A[i:i + K]) for i in range(len(A) - K))
    hits = {}
    for name, v, sz in syms:
        s = (v - abase) // 4; n = sz // 4; key = tuple(A[s:s + K])
        if acnt[key] != 1: continue
        c = [j for j in idx.get(key, []) if B[j:j + n] == A[s:s + n]]
        if len(c) == 1: hits[name] = bbase + 4 * c[0]
    print('%s: %d named functions >= %d words, %d matched in %s' % (a, len(syms), K, len(hits), b))
    if out: json.dump(hits, open(out, 'w'), indent=0)
    return hits


if __name__ == '__main__':
    main(*sys.argv[1:])
