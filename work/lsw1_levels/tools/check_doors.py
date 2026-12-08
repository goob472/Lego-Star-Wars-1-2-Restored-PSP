r"""Static route check of every converted LSW1 level: door blocks of each play area -> area graph.

Per level: every door's level= must name an area (manifest or LSW2), every door spline (and cam_spline) must exist in
the area's converted scene (.psc), and the level's exit (the first cut/status area after its last play area) must be
reachable from its first play area through doors. Play areas not reachable from the start are listed (bonus rooms
are entered through doors too, so these are errors unless the level enters them some other way).

usage: python work\lsw1_levels\tools\check_doors.py [build dir]   (default work\lsw1_levels\build)
exit code 0 = every level passes.
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'build'))
BS = chr(92)
man = json.load(open(os.path.join(B, 'manifest.json')))
areas = {a['id']: a for a in man['areas']}
byname = {a['name'].lower(): a for a in man['areas']}
pairs = {}
for ln in open(os.path.join(B, 'pairs_lsw1.txt')):
    k, _, v = ln.rstrip('\n').partition('=')
    pairs[k.lower().replace(BS, '/')] = v
DOOR = re.compile(r'door_start(.*?)door_end', re.S | re.I)


def area_files(a):
    d = a['files_dir'].lower().replace(BS, '/'); n = a['name'].lower()
    return pairs.get('%s/%s.txt' % (d, n)), pairs.get('%s/%s.psc' % (d, n))


def doors(a):
    txt, psc = area_files(a)
    if not txt: return None, None
    t = open(txt, 'rb').read().decode('latin-1')
    t = re.sub(r'//[^\n]*', '', t)
    out = []
    for m in DOOR.finditer(t):
        body = m.group(1)
        g = lambda k: (re.search(r'\b%s\s*=\s*"([^"]*)"' % k, body, re.I) or [None, None])[1]
        out.append(dict(spline=g('spline'), level=g('level'), cam=g('cam_spline'), oneway=bool(re.search(r'\b1_way\b', body))))
    sc = open(psc, 'rb').read().lower() if psc and os.path.exists(psc) else None
    return out, sc


bad = 0; lines = []
for L in man['levels']:
    if L.get('native'): continue
    ids = L['areas']; kinds = [areas[i]['kind'] for i in ids]
    plays = [i for i in ids if areas[i]['kind'] == 'play']
    if not plays: lines.append('%s: no play areas' % L['code']); bad += 1; continue
    last = ids.index(plays[-1])
    exits = {areas[i]['name'].lower() for i in ids[last + 1:]} or set()
    errs = []; edges = {}
    for i in plays:
        a = areas[i]; ds, sc = doors(a)
        if ds is None: errs.append('%s: no .txt in pairs' % a['name']); continue
        if sc is None: errs.append('%s: no .psc' % a['name'])
        for d in ds:
            tgt = (d['level'] or '').lower()
            if not tgt: errs.append('%s: door %s has no level=' % (a['name'], d['spline'])); continue
            if tgt not in byname: errs.append('%s: door %s -> unknown area %s' % (a['name'], d['spline'], tgt)); continue
            if byname[tgt]['level'] != L['id']: errs.append('%s: door %s -> %s of another level' % (a['name'], d['spline'], tgt))
            for k in ('spline', 'cam'):
                if d[k] and sc is not None and d[k].lower().encode('latin-1') + b'\0' not in sc:
                    errs.append('%s: %s "%s" not in the scene' % (a['name'], k, d[k]))
            edges.setdefault(a['name'].lower(), set()).add(tgt)
    start = areas[plays[0]]['name'].lower(); seen = {start}; todo = [start]
    while todo:
        x = todo.pop()
        for y in edges.get(x, ()):
            if y not in seen: seen.add(y); todo.append(y)
    if not exits: errs.append('no area after the last play area (no exit)')
    elif not (seen & exits) and len(plays) > 0:
        # single-area vehicle/boss levels may end by script: report as a warning with the evidence
        errs.append('exit %s not reachable through doors from %s (reached %s)' % (sorted(exits), start, sorted(seen)))
    unreach = [areas[i]['name'] for i in plays if areas[i]['name'].lower() not in seen]
    if unreach: errs.append('play areas not reachable through doors: %s' % unreach)
    lines.append('%-6s %-28s %d play, exit %s: %s' % (L['code'], L['dir'].split(BS)[-1], len(plays), sorted(exits),
                                                      'OK' if not errs else 'FAIL'))
    for e in errs: lines.append('        ' + e)
    bad += bool(errs)
print('\n'.join(lines))
print('RESULT: %s (%d levels failing)' % ('PASS' if not bad else 'FAIL', bad))
sys.exit(1 if bad else 0)
