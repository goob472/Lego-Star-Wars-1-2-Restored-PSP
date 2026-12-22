"""Issue #152 by ear: record the game's output (hear.py) while two characters walk, and recognise every footstep in it.

The game's log says when a step starts; what is heard there is judged from the recording. For each LSW1 place (title: a new LSW1
game in the Diner; diner; exit; areas by number, see hear.go), with every other effect and the music silenced:
  1. every step the game asks for (in range, and near enough for half its volume) gets a voice, and is in the output;
     Control: at rest, with no step played, none is recognised;
  2. it is one of LSW1's recordings, not LSW2's of the same name. The two are nearly alike, so the answer counts when it leads the
     other game's best by MARGIN; at least 6 in 10 steps must be that clear;
  3. steps of a kind are even: loudest and quietest within RANGE dB, each measured against its own recording's place in LSW1's files.
Then the same walk with everything playing: how far steps stand above (+) or below (-) the rest at that moment, for information.
--deaf: LSW1's second recording is loaded as silence (it still gets its voice): 1. must then say WRONG with steps unheard.
--as NAME: walk as this character (the build's file name, e.g. l1battledroid), for droid steps: a guest in the Diner, elsewhere
  somebody of the area.
-v: every step printed. --water: the engine takes every floor for water (0x15df60, char +0x296), so every step is a wading one.

  LSW_DAT=<out>/PSP_GAME/USRDIR/pspdat.dat LT_GAME=<out>.iso [LT_SYMBOLS=...] \
      tools/venv-mac/bin/python work/lsw1_levels/build/test/check_steps_heard.py REC.wav [title] [199] [246] ... [--deaf] [--as NAME]
"""
import struct, sys
import numpy as np
import hear
RANGE, MARGIN = 12.0, 0.008
KINDS = ('FS_JWalkS', 'FS_JWalkM', 'FS_DWalkS', 'FS_DWalkM', 'FS_PWalkM', 'FS_WaterWade')
TAKES = {}
for k in KINDS:
    for g, d, n in (('LSW1', 'lsw1', k), ('LSW1', 'lsw1', k + '2'), ('LSW2', 'lsw2psp', k)):
        try: x, hz = hear.disc_take(d, n); TAKES['%s %s' % (g, n)] = x[:int(0.2 * hz)], hz      # its start: the rest is under the next step
        except KeyError: print('  %s has no %s' % (g, n))
of = lambda k: {t: v for t, v in TAKES.items() if t.split()[1] in (k, k + '2')}
FILE_DB = {t: hear.db(hear.loudest(v[0], int(v[1] / 20))) for t, v in TAKES.items()}
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-58s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def pace(f):
    """to and fro in long straight legs: the second character comes along, so both step"""
    for k in range(6):
        hear.home(f); f.stick(*((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, -0.7))[k]); f.wait_frames(110)
    f.stick(0, 0); f.wait_frames(20)


def base(n):
    """fs_jwalks for l1_fs_jwalks / fs_jwalks2"""
    n = n[3:] if n.startswith('l1_') else n
    return next((k for k in KINDS if n in (k.lower(), k.lower() + '2')), None)


args = sys.argv[1:]; deaf = '--deaf' in args; water = '--water' in args; every = '-v' in args; who = None
if every: args.remove('-v')
if water: args.remove('--water')
if deaf: args.remove('--deaf')
if '--as' in args: i = args.index('--as'); who = args[i + 1]; del args[i:i + 2]
places = args[1:] or ['title']; ear = hear.launch(args[0], music=False); f = ear.f; done = False
try:
    hear.new_game(f, places[0] == 'title'); f.wait_frames(400); ear.listen()
    if water: f.write(hear.G(0x15df60), struct.pack('<2I', 0x03e00008, 0x34020001))      # jr ra ; v0 = 1
    if who: hear.buy(f, (who,))
    steps = {n for n in ear.name.values() if base(n)}
    for w in places:
        if not hear.go(f, w): check('%s reached' % w, False); continue
        if who and not (hear.tag(f, who) if w in ('title', 'diner', 'exit') else hear.become(f, (who,))): check('%s: walks as %s' % (w, who), False); continue
        if deaf and w == places[0]: ear.blank('fs_waterwade2' if water else 'fs_dwalks2' if who else 'fs_jwalks2')
        ear.start(); hear.walk(f, 300); ear.calibrate(ear.stop())
        ear.solo(steps); f.wait_frames(200); ear.start(); hear.circle(f, 3); pace(f); ev = [e for e in ear.stop(faint=False) if e[0] in steps]
        asked = [n for n in ear.asked if n in steps]; heard = []
        for k in KINDS:
            mine = [e for e in ev if base(e[0]) == k]
            heard += [(k, e, h) for e, h in zip(mine, ear.identify(mine, of(k)))]
        # two characters stepping within one recording's length cover each other in part: those are heard, but not judged further
        best = lambda h, g: max((s for t, s in h.scores.items() if t.startswith(g)), default=0)
        clear = [(k, e, h) for k, e, h in heard if h.sure >= 0.6 and h.above > -2 and not h.shared
                 and abs(best(h, 'LSW1') - best(h, 'LSW2')) >= MARGIN]
        if every:
            print('     offset', ear.off, ear.spread)
            for k, e, h in heard: print('    ', e, h)
        by = {}
        for k, e, h in clear: by.setdefault(h.take, []).append(h.level)
        for t, v in sorted(by.items()): print('     %-20s %3d times, %.0f to %.0f dB' % (t, len(v), min(v), max(v)))
        # not recognised: silent, or under another step that started within a quarter of a second (the two characters walk together)
        missed = [e for k, e, h in heard if h.sure < 0.3 and not h.shared]
        silent = [e for e in missed if not any(o != e and abs(o[1] - e[1]) < 45 for o in ev)]
        covered = len(missed) - len(silent); together = sum(h.shared for k, e, h in heard)
        print('     steps: %d asked for, %d voices, %d recognised, %d clear, %d under another step, %d started together with another' % (len(asked), len(ev), len(heard) - len(missed), len(clear), covered, together))
        check('1. %s: every step is heard' % w, len(ev) >= 15 and len(ev) == len(asked) and not silent and covered <= 0.2 * len(ev), unheard=len(silent), first=silent[:2])
        t0 = ear.clock(); f.wait_frames(330); quiet = {e[1] for e in ear.log}; ear.stop()
        gaps = [('', t) for t in range(t0 + 90, t0 + 900, 60) if not any(-120 < q - t < 90 for q in quiet)]
        ghosts = [h.sure for h in ear.identify(gaps, TAKES)]
        check('   %s: control: nothing heard at rest' % w, len(ghosts) >= 3 and max(ghosts) < 0.3, places=len(ghosts), surest=max(ghosts, default=None))
        wrong = [h for k, e, h in heard if h.sure >= 0.5 and best(h, 'LSW2') - best(h, 'LSW1') >= MARGIN]
        check('2. %s: only LSW1\'s recordings' % w, len(clear) >= 0.6 * len(heard) > 0 and not wrong, lsw2=len(wrong), clear=len(clear), of=len(heard))
        for k in KINDS:
            lev = [h.level - FILE_DB[h.take] + FILE_DB['LSW1 ' + k] for q, e, h in clear if q == k]
            if len(lev) >= 3: check('3. %s: %s even' % (w, k), max(lev) - min(lev) <= RANGE and not any(h.take.startswith('LSW2') for q, e, h in clear if q == k),
                                   quietest=round(min(lev), 1), loudest=round(max(lev), 1))
        ear.solo(None); f.wait_frames(200); ear.start(); hear.circle(f, 2); mix = [e for e in ear.stop() if e[0] in steps]
        over = [h.above for k in KINDS for h in ear.identify([e for e in mix if base(e[0]) == k], of(k)) if h.sure > 0.3]
        print('     with the other effects on: %d of %d steps recognised, median %s dB over the rest' % (len(over), len(mix), round(float(np.median(over)), 1) if over else '-'))
    done = True
finally:
    print('RESULT', 'PASS' if done and res and all(res) else 'FAIL', flush=True)
    f.kill()
