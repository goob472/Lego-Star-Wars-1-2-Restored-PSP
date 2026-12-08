r"""Install Dexter and WA-7 (LSW1 PS2 models, animations, .txt) as NEW characters for the Diner build.

Uses LSW1-PSP's install_lsw1_native for just these two (own skeleton + LSW1 animations + a charstxt.fpk registry
entry; LSW2's own files and registry entries are kept: the registry is rewritten with every LSW2 entry plus these).
They get table ids 240/241 from gen_chars_ext.py (no LSW2 slot is touched); this step writes <out>/chars.json with
the folder/name the registry uses, and gen_chars_ext.py takes the table strings from it.

Run from the LSW1-PSP folder after its extract steps (same as diner_install.py):
    cd LSW1-PSP && python ..\work\diner\tools\diner_chars.py ..\work\diner\build\diner
  -> <out>/pairs_chars.txt (for add_files.py) + <out>/chars.json
"""
import os, sys, json
sys.path.insert(0, os.path.join(os.getcwd(), 'tools'))
import install_lsw1_native as N

WANT = ['dexter', 'wa7']


def main():
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    N.main(WANT)
    rep = json.load(open('build/lsw1native/report.json'))
    got = {r['name'].lower(): r for r in rep if 'error' not in r and not r.get('model_only')}
    miss = [w for w in WANT if w not in got]
    if miss: raise SystemExit('diner_chars: not installed: %s (see build/lsw1native/report.json)' % miss)
    for w in WANT:
        # native_lsw2 = LSW2's disc already has this character (Dexter: chars\Dexter): its own files are used and
        # nothing is overwritten (the shipped Diner archive v8 uses LSW2's Dexter). Only a replaced entry is an error.
        if got[w].get('replaced'):
            raise SystemExit('diner_chars: %s would replace an LSW2 character (%s)' % (w, got[w]))
    pairs = []
    for ln in open('build/lsw1native/pairs.txt'):
        if '=' not in ln: continue
        arc, p = ln.strip().split('=', 1)
        pairs.append('%s=%s' % (arc.replace('/', '\\'), os.path.abspath(p)))
    open(os.path.join(out, 'pairs_chars.txt'), 'w').write('\n'.join(pairs) + '\n')
    json.dump({w: [got[w]['folder'], got[w]['name']] for w in WANT}, open(os.path.join(out, 'chars.json'), 'w'), indent=1)
    print('diner_chars: %s, %d archive files -> %s' % (', '.join('%s (chars\\%s)' % (w, got[w]['folder']) for w in WANT),
                                                       len(pairs), out))


if __name__ == '__main__':
    main()
