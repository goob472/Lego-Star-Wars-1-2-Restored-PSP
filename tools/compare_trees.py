r"""Rigid file-by-file comparison of two folders, or of two TT .dat archives by their CONTENTS (entry names + bytes).

    python tools/compare_trees.py A B            folders (paths compared case-insensitively)
    python tools/compare_trees.py --dat A.dat B.dat
Prints counts and the first differences; exit 0 only when both sides have the same names and identical bytes.
"""
import hashlib, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'LSW1-PSP', 'tools'))


def tree(r):
    out = {}
    for dp, dn, fn in os.walk(r):
        for n in fn:
            p = os.path.join(dp, n)
            out[os.path.relpath(p, r).replace(os.sep, '/').lower()] = p
    return out


def sha(b): return hashlib.sha1(b).hexdigest()


def cmp_dirs(a, b):
    A, B = tree(a), tree(b)
    common = sorted(set(A) & set(B))
    diff = [k for k in common if os.path.getsize(A[k]) != os.path.getsize(B[k]) or
            sha(open(A[k], 'rb').read()) != sha(open(B[k], 'rb').read())]
    return len(A), len(B), diff, sorted(set(A) - set(B)), sorted(set(B) - set(A))


def cmp_dats(a, b):
    from ttdat import TTDat
    da, db = TTDat(a), TTDat(b)
    A = {k.lower(): k for k in da.files}; B = {k.lower(): k for k in db.files}
    common = sorted(set(A) & set(B))
    diff = [k for k in common if sha(da.read(A[k])) != sha(db.read(B[k]))]
    r = len(A), len(B), diff, sorted(set(A) - set(B)), sorted(set(B) - set(A))
    da.f.close(); db.f.close()
    return r


def main():
    args = sys.argv[1:]
    if not args: sys.exit(__doc__)
    dat = args[0] == '--dat'
    if dat: args = args[1:]
    na, nb, diff, only_a, only_b = (cmp_dats if dat else cmp_dirs)(args[0], args[1])
    ok = not diff and not only_a and not only_b
    print('%s: A %d, B %d, differ %d, only A %d, only B %d -> %s' % ('archives' if dat else 'folders', na, nb, len(diff),
          len(only_a), len(only_b), 'IDENTICAL' if ok else 'DIFFERENT'))
    for lab, l in (('differ', diff), ('only A', only_a), ('only B', only_b)):
        if l: print('  %s: %s%s' % (lab, ', '.join(l[:8]), ' ...' if len(l) > 8 else ''))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
