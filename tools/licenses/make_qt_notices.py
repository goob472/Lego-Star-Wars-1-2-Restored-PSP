"""Write qt-third-party.txt: the notices of the code inside the Qt libraries the Setup ships, from Qt's own lists.

    python tools/licenses/make_qt_notices.py 6.12.1       (run again when the PySide6 version changes; needs the network)

Reads every qt_attribution.json of qtbase, qtsvg and qtimageformats at that version on GitHub, without the parts that are
only for other systems, for tests or for Qt modules the Setup does not ship. One list serves Windows and macOS.
"""
import json
import os
import posixpath
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SKIP = ('cmake/', 'tests/', 'examples/', 'util/', 'doc/', 'src/testlib/', 'src/testinternal/', 'src/3rdparty/android/', 'src/3rdparty/gradle/', 'src/3rdparty/wasm/',
        'src/3rdparty/wayland/', 'src/3rdparty/xcb/', 'src/3rdparty/sqlite/')


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'python'}), timeout=60) as r: return r.read().decode('utf-8', 'replace')


def main(ver):
    jobs = []
    for repo in ('qtbase', 'qtsvg', 'qtimageformats'):
        t = json.loads(get('https://api.github.com/repos/qt/%s/git/trees/v%s?recursive=1' % (repo, ver)))
        if t.get('truncated'): raise SystemExit('%s: the file list is not complete' % repo)
        jobs += [(repo, f['path']) for f in t['tree'] if f['path'].endswith('qt_attribution.json') and not f['path'].startswith(SKIP)]

    def part(job):
        repo, path = job; raw = 'https://raw.githubusercontent.com/qt/%s/v%s/' % (repo, ver); out = []
        d = json.loads(get(raw + path), strict=False)
        for e in d if isinstance(d, list) else [d]:
            c = e.get('Copyright', ''); c = '\n'.join(c) if isinstance(c, list) else c
            fs = e.get('LicenseFiles') or [e['LicenseFile']] if e.get('LicenseFiles') or e.get('LicenseFile') else []
            urls = [posixpath.normpath(posixpath.join(posixpath.dirname(path), f)) for f in fs]
            if not fs:                                    # only an ID, e.g. "Apache-2.0 OR MIT": Qt keeps those texts in LICENSES
                ids = [x for x in re.split(r'\s+(?:AND|OR|WITH)\s+|[()\s]+', e.get('LicenseId', '')) if x]
                if not ids and 'public domain' not in e.get('License', '').lower(): raise SystemExit('%s: %s has no licence text' % (path, e['Name']))
                urls = ['LICENSES/%s.txt' % x for x in ids if 'public-domain' not in x.lower()]
            try: texts = [(u, get(raw + u).strip()) for u in urls]
            except OSError as err: raise SystemExit('%s: %s: %s (%s)' % (path, e['Name'], urls, err))
            out.append((e['Name'], e.get('License', ''), c.strip(), texts))
        return out
    with ThreadPoolExecutor(8) as ex: parts = sorted((e for p in ex.map(part, jobs) for e in p), key=lambda e: e[0].lower())
    seen = {}; t = 'Qt %s contains code from these projects:\n' % ver + ''.join('  %s (%s)\n' % e[:2] for e in parts)
    for name, lic, c, files in parts:
        t += '\n\n%s\n%s\n%s\n%s\n' % ('-' * 78, name, lic, c)
        for f, text in files:
            if text in seen: t += '\nLicense text: the same as for %s above.\n' % seen[text]
            else: seen[text] = name; t += '\n%s\n' % text
    t = '\n'.join(ln.rstrip() for ln in t.replace('\r', '').replace('\f', '').split('\n'))
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qt-third-party.txt'), 'w', encoding='utf-8', newline='\n') as f: f.write(t)
    print('%d parts, %d licence texts, %d bytes' % (len(parts), len(seen), len(t)))


if __name__ == '__main__':
    main(sys.argv[1])
