"""Merges of shared archive files, so that Diner + LSW1 levels (+ characters) are written in ONE pass (add_files.py is
last-write-wins per archive name). Each function starts from LSW2's own original and only ADDS."""
import os, re, sys
sys.dont_write_bytecode = True
BS = chr(92)


def merge_fpk(base, extras):
    """chars\\charstxt.fpk: LSW2 registry + every entry of the extra registries (each is LSW2's + its own entries).
    LSW2 entries always win (never replaced); a name added by two extras must carry the same data.
    Returns (bytes, report string)."""
    import fpk
    b = fpk.read(open(base, 'rb').read())
    reg = {f['name'].split(BS)[-1][:-4].lower(): dict(name=f['name'], data=f['data']) for f in b['files']}
    lsw2 = dict(reg); added = {}; conflicts = []
    for x in extras:
        for f in fpk.read(open(x, 'rb').read())['files']:
            k = f['name'].split(BS)[-1][:-4].lower(); e = dict(name=f['name'], data=f['data'])
            if k in lsw2:
                if lsw2[k]['data'] != f['data'] or lsw2[k]['name'] != f['name']: conflicts.append(k)
                continue
            if k in added and added[k]['data'] != f['data']: raise SystemExit('charstxt: %s differs between extras' % k)
            added[k] = e; reg[k] = e
    regs = sorted(reg.values(), key=lambda f: f['name'].upper(), reverse=True)     # as install_lsw1_native
    rep = '%d LSW2 + %d added%s' % (len(lsw2), len(added), (', kept LSW2 over %s' % sorted(set(conflicts))) if conflicts else '')
    return fpk.write([dict(name=f['name'], data=f['data']) for f in regs], b['x']), rep


def write_text(add, src_dir, langs, put):
    """stuff/text/<lang>.txt = LSW2's file + `id "string"` lines for NEW ids (an id LSW2 already has is never
    overwritten; empty strings are written as a bare id like LSW2's empty crawl paragraphs). Returns files written."""
    n = 0
    for lang in langs:
        p = os.path.join(src_dir, lang + '.txt')
        if not os.path.exists(p): continue
        raw = open(p, 'rb').read(); bom = raw.startswith(b'\xef\xbb\xbf')
        s = raw.decode('utf-8-sig', 'replace')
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
