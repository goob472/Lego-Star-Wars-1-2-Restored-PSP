"""Check that installer data files hold no game data.

    python tools/audit_data.py --orig-psp ORIG_FOLDER [--orig-entries DIR] [installer/data/main.js]

For every delta, each stored (ADD) run is searched for in the user's original source file: any run of 16 or more
bytes that also appears in the original would mean game bytes were stored instead of referenced.  Prints the
number of new bytes per file and fails on any hit.
"""
import argparse, base64, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import delta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = 16


def load(path):
    s = open(path).read()
    return json.loads(s[s.index('.main = ') + 8:s.rindex('; })')])


def check(name, src, d64):
    d = base64.b64decode(d64)
    _, add, runs = delta.stats(d)
    windows = set(src[i:i + W] for i in range(0, max(0, len(src) - W + 1)))
    hits = sum(1 for r in runs for i in range(0, len(r) - W + 1) if r[i:i + W] in windows)
    print('%-40s new bytes %7d   game-data hits %d' % (name, add, hits))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--orig-psp', required=True)
    ap.add_argument('--orig-entries')
    ap.add_argument('data', nargs='?', default=os.path.join(ROOT, 'installer', 'data', 'main.js'))
    a = ap.parse_args()
    data = load(a.data)
    bad = 0
    for o in data['outputs']:
        if 'delta' in o:
            bad += check(o['path'], open(os.path.join(a.orig_psp, *o['from'].split('/')), 'rb').read(), o['delta'])
    for arc in data['archives']:
        if a.orig_entries:
            get = lambda n: open(os.path.join(a.orig_entries, *n.split('/')), 'rb').read()
        else:
            import ttdat
            ap_ = os.path.join(a.orig_psp, *arc['path'].split('/'))
            toc = {e[0]: e for e in ttdat.read_toc(ap_)}

            def get(n):
                _, off, zs, _, _ = toc[n]
                with open(ap_, 'rb') as f:
                    f.seek(off)
                    return f.read(zs)
        for e in arc['entries']:
            bad += check(e['name'], get(e['name']), e['delta'])
    print('AUDIT', 'FAILED' if bad else 'OK: no game data stored')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
