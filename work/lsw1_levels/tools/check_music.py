r"""Rigid music check of a built LSW1 game folder (no emulator).

For every LSW1 level (manifest, not native): its level .txt in the archive must set music="X" where X is the level's
LSW1 track (install_lsw1_levels.MUSIC), music.txt must register X, and X.at3 must exist in the game folder's
USRDIR/audio/_music (converted, or LSW2's own copy from the disc). Every track music.txt registers must be a file of
exactly that name, case included: the player opens audio/_music/<name>.at3 and PPSSPP finds ISO files
case-sensitively (Negotiations had no music with "Ep1_1_Quiet" listed for LSW2's ep1_1_quiet.at3); the same for the
quiactpair/quiambpair partners and, in audio/_cutscenes, the cutscene streams. Every LSW1 cut's sfx= must be registered
as a cutscene (the cut finds it there, case ignored). The Diner (map_e / Episode4Ending_A) must use DexInside/DexOutside.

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
exact = {f[:-4] for f in os.listdir(os.path.join(USR, 'audio', '_music')) if f.lower().endswith('.at3')}
files = {f.lower() for f in exact}
cutx = {f[:-4] for f in os.listdir(os.path.join(USR, 'audio', '_cutscenes')) if f.lower().endswith('.at3')}
# every name music.txt registers is opened in its folder as spelled there: music and the pairs in _music, cutscene
# streams in _cutscenes
bad = ['music.txt %s "%s": no file of exactly that name (case) in audio/%s' % (k, n, '_cutscenes' if k == 'cutscene' else '_music')
       for k, r in re.findall(r'(?im)^\s*(music|quiactpair|quiambpair|cutscene)\s+(.*)$', mt)
       for n in re.findall(r'"([^"]+)"', r) if n not in (cutx if k.lower() == 'cutscene' else exact)]
# a cut's sfx="X" is looked up among the cutscene registrations ignoring case and opened by the registered name; LSW1
# cuts are held to the exact registered spelling anyway (LSW2's own episode6ending names "Episdoe6Ending", which LSW2
# never shipped)
cregx = set(re.findall(r'(?im)^\s*cutscene\s+"([^"]+)"', mt)); creg = {n.lower() for n in cregx}
for f in sorted(x for x in d.files if x.startswith('cut/lsw1/') and x.endswith('.txt')):
    for n in re.findall(r'(?im)^\s*sfx\s*=\s*"([^"]+)"', d.read(f).decode('latin-1')):
        if n not in cregx: bad.append('%s: sfx "%s" not registered (exact spelling) as a cutscene in music.txt' % (f, n))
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
print('music.txt: %d tracks registered, %d .at3 in _music; %d cutscene streams registered, %d .at3 in _cutscenes'
      % (len(reg), len(files), len(creg), len(cutx)))
for b in bad: print('  FAIL', b)
print('RESULT:', 'PASS' if not bad else 'FAIL')
sys.exit(1 if bad else 0)
