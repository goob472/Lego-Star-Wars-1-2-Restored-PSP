"""Spread function names from a named MIPS ELF into a stripped one along the call graph.

symprop.py <named.elf> <stripped.elf> <seed.json> [out.json]
seed.json: {name: address in stripped} (e.g. from symmatch.py). For every named pair (f in A, g in B), the two
bodies are aligned (difflib over normalised instructions, see symmatch.norm); a jal that lines up in both gives
callee(A) -> callee(B). A callee is named when every vote it gets agrees and its size is plausible, then it is
used as a pair itself, until nothing new is found.
Stripped function bounds: jal targets (plus seeds), each running to the next start."""
import bisect, collections, difflib, json, struct, sys
import symmatch


def jal_targets(text, base):
    W = struct.unpack('<%dI' % (len(text) // 4), text[:len(text) // 4 * 4])
    return W, {((base + 4 * i) & 0xf0000000) | ((w & 0x3ffffff) << 2) for i, w in enumerate(W) if w >> 26 == 3}


def main(a, b, seed, out=None, quiet=False):
    abase, atext, syms = load_all(a)
    bbase, btext, _ = symmatch.load(b)
    AW = struct.unpack('<%dI' % (len(atext) // 4), atext[:len(atext) // 4 * 4])
    BW, bstarts = jal_targets(btext, bbase)
    have = json.load(open(seed)) if isinstance(seed, str) else dict(seed)
    bstarts |= set(have.values())
    bstarts = sorted(s for s in bstarts if bbase <= s < bbase + len(btext))
    aname = {v: n for n, v, sz in syms}
    asize = {n: sz for n, v, sz in syms}
    aaddr = {n: v for n, v, sz in syms}

    def bbody(s):
        i = bisect.bisect_right(bstarts, s)
        e = bstarts[i] if i < len(bstarts) else bbase + len(btext)
        return (s - bbase) // 4, (e - bbase) // 4

    def calls(W, base, s, e):
        out = []
        for i in range(s, e):
            if W[i] >> 26 == 3: out.append((i - s, ((base + 4 * i) & 0xf0000000) | ((W[i] & 0x3ffffff) << 2)))
        return out

    taken = {v: n for n, v in have.items()}
    done = set(); rounds = 0
    while True:
        votes = collections.defaultdict(collections.Counter)
        for n, g in list(have.items()):
            if n in done or n not in aaddr: continue
            done.add(n)
            fs = (aaddr[n] - abase) // 4; fe = fs + asize[n] // 4
            gs, ge = bbody(g)
            if ge - gs > 4 * (fe - fs) + 64: ge = gs + 4 * (fe - fs) + 64
            na = [symmatch.norm(w) for w in AW[fs:fe]]; nb = [symmatch.norm(w) for w in BW[gs:ge]]
            sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
            if sm.ratio() < 0.5: continue
            amap = {}
            for i, j, k in sm.get_matching_blocks():
                for d in range(k): amap[i + d] = j + d
            ca = dict(calls(AW, abase, fs, fe)); cb = dict(calls(BW, bbase, gs, ge))
            for ia, ta in ca.items():
                if ia in amap and amap[ia] in cb and ta in aname:
                    votes[aname[ta]][cb[amap[ia]]] += 1
        new = 0
        for n, c in votes.items():
            if n in have or len(c) != 1: continue
            t = next(iter(c))
            if t in taken: continue
            have[n] = t; taken[t] = n; new += 1
        rounds += 1
        if not quiet: print('round %d: +%d (total %d)' % (rounds, new, len(have)))
        if not new: break
    if out: json.dump(have, open(out, 'w'), indent=0)
    return have


def load_all(path):
    """Like symmatch.load, but every function symbol (no minimum size)."""
    old = symmatch.MIN; symmatch.MIN = 1
    try: return symmatch.load(path)
    finally: symmatch.MIN = old


if __name__ == '__main__':
    main(*sys.argv[1:])
