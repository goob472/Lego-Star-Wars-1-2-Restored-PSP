r"""Static check: script commands (.scp) and level-file keywords (.txt) used by the converted LSW1 levels that the PSP
engine (BOOT.BIN strings) does not know. Unknown words are ignored by the PSP parsers, so each one is behaviour LSW1
had and our build silently lacks.
usage: python work\lsw1_levels\tools\check_keywords.py
"""
import os, re, sys, collections
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
FILES = os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'lsw1', 'files', 'levels', 'lsw1')
BOOT = open(os.path.join(ROOT, 'LEGO Star Wars II - PSP', 'PSP_GAME', 'SYSDIR', 'BOOT.BIN'), 'rb').read().lower()
known = lambda w: (b'\0' + w.lower().encode() + b'\0') in BOOT or (w.lower().encode() + b'=') in BOOT or \
    (b'\0' + w.lower().encode() + b'=') in BOOT
scp = collections.defaultdict(set); txt = collections.defaultdict(set)
for d, _, fs in os.walk(FILES):
    for f in fs:
        p = os.path.join(d, f); rel = os.path.relpath(p, FILES)
        t = open(p, 'rb').read().decode('latin-1')
        t = re.sub(r'//[^\n]*|;[^\n]*', '', t)
        if f.endswith('.scp'):
            for m in re.finditer(r'(?m)^\s*(?:if\s+)?([A-Za-z_][A-Za-z0-9_]*)', t):
                w = m.group(1)
                if w.lower() in ('state', 'conditions', 'actions', 'if', 'goto', 'and', 'or'): continue
                scp[w].add(rel.split(os.sep)[2] if rel.count(os.sep) > 2 else rel)
        elif f.endswith('.txt') and os.sep + 'ai' + os.sep not in p:
            for m in re.finditer(r'(?m)(?:^|,)\s*([A-Za-z_][A-Za-z0-9_]*)\s*(?==|,|$)', t):
                txt[m.group(1)].add(rel.split(os.sep)[2] if rel.count(os.sep) > 2 else rel)
for name, d in (('script commands', scp), ('level .txt keywords', txt)):
    unk = sorted(w for w in d if not known(w))
    print('== %s: %d used, %d unknown to the PSP engine' % (name, len(d), len(unk)))
    for w in unk: print('  %-28s %s' % (w, ', '.join(sorted(d[w])[:8]) + (' ...' if len(d[w]) > 8 else '')))
