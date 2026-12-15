r"""Rigid check of the sound list of a built game folder (no emulator), issue #64.

Every other recording of a sound LSW2 lists (an LSW1 Group whose leader LSW2's audio.cfg has, e.g. FS_JWalkS2 of
FS_JWalkS) that the built audio\audio.cfg has must play with LSW2's settings for that sound: the same volume, volume_rnd,
pitch_rnd, near, far and PRI as the leader's line (src/lsw1_variants.c picks among all recordings in LSW1's areas). With
LSW1's own settings every other footstep was at full volume and carried further than LSW2's.

usage: python work\lsw1_levels\tools\check_sfx.py [GAME_FOLDER]   (default work\testgame\LSW2_LSW1_levels)
"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
from ttdat import TTDat
GAME = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'work', 'testgame', 'LSW2_LSW1_levels'))
rx = re.compile(r'\s*Sample\s+name\s+"([^"]+)"\s+fname\s+"([^"]+)"(.*)', re.I)
KEYS = ('pitch_rnd', 'volume', 'volume_rnd', 'near', 'far', 'pri')


def samples(text):
    return {m.group(1).lower(): m.group(3) for l in text.replace('\r', '').split('\n') for m in [rx.match(l)] if m}


def settings(rest):
    out = {}
    for k in KEYS:
        m = re.search(r'(?i)(?<![\w.])%s\s+(-?[\d.]+)' % k, rest); out[k] = float(m.group(1)) if m else None
    return out


lsw2 = samples(open(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw2psp', 'audio', 'audio.cfg'), 'rb').read().decode('latin-1'))
built = samples(TTDat(os.path.join(GAME, 'PSP_GAME', 'USRDIR', 'pspdat.dat')).read('audio/audio.cfg').decode('latin-1'))
bad, n = [], 0
for l in open(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'audio', 'audio.cfg'), 'rb').read().decode('latin-1').replace('\r', '').split('\n'):
    q = re.findall(r'"([^"]+)"', l.split(';')[0]) if re.match(r'\s*Group\b', l, re.I) else []
    if not q or q[0].lower() not in lsw2: continue
    want = settings(lsw2[q[0].lower()])
    for v in q[1:]:
        if v.lower() in lsw2 or v.lower() not in built: continue      # LSW2's own sample, or not installed
        n += 1; got = settings(built[v.lower()])
        if got != want: bad.append('%s (of %s): %s' % (v, q[0], {k: (got[k], want[k]) for k in KEYS if got[k] != want[k]}))
for b in bad: print('  WRONG', b)
print('%d other recordings of LSW2 sounds checked' % n)
print('RESULT: %s' % ('PASS' if n and not bad else 'FAIL'))
