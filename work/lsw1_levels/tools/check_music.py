r"""Rigid music check of a built LSW1 game folder (no emulator).

For every LSW1 level (manifest, not native): its level .txt in the archive must set music="X" where X is the level's
LSW1 track (install_lsw1_levels.MUSIC), music.txt must register X, and X.at3 must exist in the game folder's
USRDIR/audio/_music (converted, or LSW2's own copy from the disc). Also every quiambpair partner must exist, and the
Diner (map_e / Episode4Ending_A) must use DexInside/DexOutside.

usage: python work\lsw1_levels\tools\check_music.py [GAME_FOLDER]   (default work\testgame\LSW2_LSW1_levels)
"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
from ttdat import TTDat
GAME = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'work', 'testgame', 'LSW2_LSW1_levels'))
USR = os.path.join(GAME, 'PSP_GAME', 'USRDIR')
man = json.load(open(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'manifest.json')))
MUSIC = {}
src = open(os.path.join(ROOT, 'LSW1-PSP', 'tools', 'install_lsw1_levels.py'), encoding='utf-8').read()
exec(re.search(r'(?s)^MUSIC = \{.*?\}\n', src, re.M).group(0), {}, MUSIC); MUSIC = MUSIC['MUSIC']
d = TTDat(os.path.join(USR, 'pspdat.dat'))
mt = d.read('audio/music.txt').decode('latin-1')
reg = {m.lower() for m in re.findall(r'(?im)^\s*music\s+"([^"]+)"', mt)}
files = {f[:-4].lower() for f in os.listdir(os.path.join(USR, 'audio', '_music')) if f.lower().endswith('.at3')}
bad = []
for L in man['levels']:
    if L.get('native') or L['code'] not in MUSIC: continue
    want = MUSIC[L['code']]
    p = ('levels/' + L['dir'] + '/' + L['file'] + '.txt').replace(chr(92), '/').lower()
    if p not in d.files: bad.append('%s: no level txt %s' % (L['code'], p)); continue
    t = d.read(p).decode('latin-1')
    m = re.search(r'(?im)^\s*music\s*=\s*"([^"]+)"', t)
    got = m.group(1) if m else None
    ok = got and got.lower() == want.lower() and want.lower() in reg and want.lower() in files
    print('%-9s music=%-18s want %-18s registered %-5s file %-5s %s' % (L['code'], got, want, want.lower() in reg,
                                                                      want.lower() in files, 'OK' if ok else 'FAIL'))
    if not ok: bad.append(L['code'])
for a, b in re.findall(r'(?im)^\s*quiambpair\s+"([^"]+)"\s+"([^"]+)"', mt):
    for x in (a, b):
        if x.lower() not in files: bad.append('quiambpair %s: no %s.at3' % (a, x))
for x in ('dexinside', 'dexoutside'):
    if x not in files or x not in reg: bad.append('Diner track %s missing' % x)
print('music.txt: %d tracks registered, %d .at3 in _music' % (len(reg), len(files)))
for b in bad: print('  FAIL', b)
print('RESULT:', 'PASS' if not bad else 'FAIL')
sys.exit(1 if bad else 0)
