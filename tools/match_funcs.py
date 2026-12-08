"""Match PS2 (SLUS) functions to PSP (BOOT.BIN) functions using Ghidra dumps.

Anchors: functions referencing the same set of unique strings.
Propagation: repeatedly, for a matched pair, pair up their callees/callers whose
signature (relative size, string set, callee count) is closest and unambiguous.

Writes work/func_map.tsv: ps2_entry, psp_entry, method, confidence, ps2_size, psp_size
Usage: python match_funcs.py [ps2_entry ...]   (prints the mapping for those entries)
Env MF_SRC / MF_DST / MF_OUT: other dump folders / output (e.g. dump_lsw1 -> dump_psp, func_map_lsw1.tsv).
"""
import csv, os, sys
from collections import defaultdict

W = os.path.join(os.path.dirname(__file__), "..", "work")
csv.field_size_limit(10**8)


def load(name):
    funcs = {}
    with open(os.path.join(W, name, "index.tsv"), encoding="utf-8", errors="replace") as f:
        r = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        next(r)
        for row in r:
            row += [""] * (6 - len(row))
            e, size, ncall, callees, strs, glob = row[:6]
            if not size.isdigit():
                continue  # a string with a stray line break split this row
            funcs[e] = dict(size=int(size), ncallers=int(ncall),
                            callees=[c for c in callees.split(",") if c],
                            strs=tuple(sorted(set(s for s in strs.split(" | ") if s))))
    callers = defaultdict(list)
    for e, f in funcs.items():
        for c in f["callees"]:
            callers[c].append(e)
    for e in funcs:
        funcs[e]["callers"] = callers.get(e, [])
    return funcs


def sim(a, b):
    """0..1 similarity of two functions by size, callee count, caller count, strings."""
    sz = min(a["size"], b["size"]) / max(a["size"], b["size"], 1)
    nc = 1 - abs(len(a["callees"]) - len(b["callees"])) / max(len(a["callees"]), len(b["callees"]), 1)
    nr = 1 - abs(len(a["callers"]) - len(b["callers"])) / max(len(a["callers"]), len(b["callers"]), 1)
    sa, sb = set(a["strs"]), set(b["strs"])
    st = len(sa & sb) / len(sa | sb) if (sa or sb) else 1.0
    return 0.35 * sz + 0.2 * nc + 0.1 * nr + 0.35 * st


def main():
    ps2, psp = load(os.environ.get("MF_SRC", "dump_ps2")), load(os.environ.get("MF_DST", "dump_psp"))
    m, rev, how = {}, {}, {}

    def add(a, b, method, conf):
        if a in m or b in rev:
            return False
        m[a], rev[b], how[a] = b, a, (method, conf)
        return True

    # 1. unique string-set anchors
    by_strs2, by_strs3 = defaultdict(list), defaultdict(list)
    for e, f in ps2.items():
        if f["strs"]:
            by_strs2[f["strs"]].append(e)
    for e, f in psp.items():
        if f["strs"]:
            by_strs3[f["strs"]].append(e)
    for k, a in by_strs2.items():
        if len(a) == 1 and len(by_strs3.get(k, [])) == 1:
            add(a[0], by_strs3[k][0], "strings", round(sim(ps2[a[0]], psp[by_strs3[k][0]]), 2))

    # 2. propagate through the call graph
    changed = True
    while changed:
        changed = False
        for a, b in list(m.items()):
            for rel in ("callees", "callers"):
                ca = [x for x in ps2[a][rel] if x in ps2 and x not in m]
                cb = [x for x in psp[b][rel] if x in psp and x not in rev]
                if not ca or not cb:
                    continue
                for x in ca:
                    scores = sorted(((sim(ps2[x], psp[y]), y) for y in cb), reverse=True)
                    best = scores[0]
                    second = scores[1][0] if len(scores) > 1 else 0
                    # require the best candidate to clearly win, both ways
                    back = max(sim(ps2[z], psp[best[1]]) for z in ca)
                    if best[0] >= 0.75 and best[0] - second >= 0.08 and back <= best[0] + 1e-9:
                        if add(x, best[1], "graph:" + rel, round(best[0], 2)):
                            changed = True
                            cb.remove(best[1])
                            if not cb:
                                break

    with open(os.path.join(W, os.environ.get("MF_OUT", "func_map.tsv")), "w", encoding="utf-8") as f:
        f.write("ps2\tpsp\tmethod\tconfidence\tps2_size\tpsp_size\n")
        for a, b in sorted(m.items()):
            f.write(f"{a}\t{b}\t{how[a][0]}\t{how[a][1]}\t{ps2[a]['size']}\t{psp[b]['size']}\n")
    print(f"matched {len(m)} of {len(ps2)} PS2 functions ({len(psp)} PSP functions)", file=sys.stderr)
    for e in sys.argv[1:]:
        e = e.lower().replace("fun_", "").zfill(8)
        print(e, m.get(e, "-"), how.get(e, ""), ps2.get(e, {}).get("size"))


if __name__ == "__main__":
    main()
