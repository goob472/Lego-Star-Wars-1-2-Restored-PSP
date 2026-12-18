"""Merges of shared archive files, so that Diner + LSW1 levels (+ characters) are written in ONE pass (add_files.py is
last-write-wins per archive name). Each function starts from LSW2's own original and only ADDS."""
import os, re, sys
sys.dont_write_bytecode = True
BS = chr(92)


def merge_fpk(base, extras):
    """chars\\charstxt.fpk: LSW2 registry + every entry of the extra registries (each is LSW2's + its own entries).
    LSW2 entries always win (never replaced), except by the same entry with lines ADDED before or after it (Yoda's hover
    animations). A name added by two extras must carry the same data, or the same plus added lines: the longer one wins.
    Returns (bytes, report string)."""
    import fpk
    def extends(new, old): o = old.strip(); return new != old and len(new) > len(old) and (new.lstrip().startswith(o) or new.rstrip().endswith(o))
    b = fpk.read(open(base, 'rb').read())
    reg = {f['name'].split(BS)[-1][:-4].lower(): dict(name=f['name'], data=f['data']) for f in b['files']}
    lsw2 = dict(reg); added = {}; conflicts = []; ext = set()
    base_all = {(f['name'], f['data']) for f in b['files']}
    for x in extras:
        for f in fpk.read(open(x, 'rb').read())['files']:
            k = f['name'].split(BS)[-1][:-4].lower(); e = dict(name=f['name'], data=f['data'])
            if k in lsw2 and f['name'] == lsw2[k]['name'] and extends(f['data'], lsw2[k]['data']):
                if k in added and added[k]['data'] != f['data']: raise SystemExit('charstxt: %s extended twice' % k)
                added[k] = e; reg[k] = e; ext.add(k); continue
            if k in lsw2:
                if (f['name'], f['data']) not in base_all: conflicts.append(k)     # an LSW2 entry itself is no conflict
                continue
            if k in added and added[k]['data'] != f['data']:
                if extends(added[k]['data'], f['data']): continue
                if not extends(f['data'], added[k]['data']): raise SystemExit('charstxt: %s differs between extras' % k)
            added[k] = e; reg[k] = e
    have = {f['name'].lower() for f in reg.values()}       # reg is keyed by file name: keep the LSW2 entries it shadows
    shadowed = [dict(name=f['name'], data=f['data']) for f in b['files'] if f['name'].lower() not in have]   # (#83)
    regs = sorted(list(reg.values()) + shadowed, key=lambda f: f['name'].upper(), reverse=True)     # as install_lsw1_native
    rep = '%d LSW2 (%s extended) + %d added%s' % (len(lsw2), sorted(ext), len(added) - len(ext), (', kept LSW2 over %s' % sorted(set(conflicts))) if conflicts else '')
    return fpk.write([dict(name=f['name'], data=f['data']) for f in regs], b['x']), rep


def write_text(add, src_dir, langs, put, replace=None):
    """stuff/text/<lang>.txt = LSW2's file + `id "string"` lines for NEW ids (an id LSW2 already has is never
    overwritten; empty strings are written as a bare id like LSW2's empty crawl paragraphs). Returns files written.
    replace: {id: (old, new)}: an id LSW2 has is changed only in the files where its string is exactly old (the line
    keeps its spacing and line end)."""
    n = 0
    for lang in langs:
        p = os.path.join(src_dir, lang + '.txt')
        if not os.path.exists(p): continue
        raw = open(p, 'rb').read(); bom = raw.startswith(b'\xef\xbb\xbf')
        s = raw.decode('utf-8-sig', 'replace')
        for i, (old, new) in (replace or {}).items():
            s, k = re.subn(r'(?m)^([ \t]*%d[ \t]+)"%s"' % (i, re.escape(old)), lambda m: m.group(1) + '"%s"' % new, s)
            if k > 1: raise ValueError('%s: text id %d %d times' % (p, i, k))
        have = {int(m.group(1)) for m in re.finditer(r'(?m)^\s*(\d+)\b', s)}
        add_l = []
        for i in sorted(add):
            if i in have: continue
            v = add[i].get(lang) or add[i].get('english') or ''
            add_l.append('%d\t"%s"\r' % (i, v.replace('"', "'")) if v else '%d\r' % i)
        if s and not s.endswith('\n'): s += '\n'
        put('stuff/text/%s.txt' % lang, (b'\xef\xbb\xbf' if bom else b'') + (s + '\n'.join(add_l) + '\n').encode('utf-8'))
        n += 1
    return n
