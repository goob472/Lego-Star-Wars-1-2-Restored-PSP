"""Add/replace files in an LSW2 PSP pspdat.dat (the project's tools\\ttdat.py can only replace files).

usage: python add_files.py <in pspdat.dat> <out pspdat.dat> @pairs.txt [@more.txt] [name=path ...]
  pairs: one 'archive\\path=local file' per line ('-' as path deletes). Uses LSW1-PSP's TTDat/write_dat.
Never writes over <in>; write the result into a work folder and copy it into a build only after the owner's OK.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', '..', 'LSW1-PSP', 'tools'))
from ttdat import TTDat, write_dat


def main():
    if len(sys.argv) < 4: raise SystemExit(__doc__)
    src, dst = sys.argv[1], sys.argv[2]
    if os.path.abspath(src) == os.path.abspath(dst): raise SystemExit('refusing to overwrite the input archive')
    d = TTDat(src)
    files = {d.names[i]: d.part(i) for i in range(len(d.entries))}   # stored uncompressed by write_dat
    args = []
    for a in sys.argv[3:]:
        args += [l.strip() for l in open(a[1:])] if a.startswith('@') else [a]
    added = replaced = deleted = 0
    for a in filter(None, args):
        k, _, v = a.partition('=')
        k = k.replace('\\', '/').lower()
        if v == '-':
            deleted += files.pop(k, None) is not None; continue
        replaced += k in files; added += k not in files
        files[k] = (v, 0, os.path.getsize(v))
    write_dat(dst, files)
    print('%s: %d added, %d replaced, %d deleted, %d files' % (dst, added, replaced, deleted, len(files)))


if __name__ == '__main__':
    main()
