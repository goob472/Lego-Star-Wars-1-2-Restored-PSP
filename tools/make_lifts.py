"""Works out the depth lifts of the LSW1 scenes (LSW1-PSP/tools/lifts.py, liftlab.py) and keeps them in tools/release_data/lifts, one file a scene.
They are numbers for the triangles of a scene (no part of the scene itself); a build only reads them. A scene that is no longer the
one they were made for (another disc, a converter that makes other parts) gets lifts worked out roughly in the build, which leaves
more wrong, and a NOTE says so: run this again after changes to gen_disp.py that move, split or sort parts.

    python tools/make_lifts.py [--jobs N] [--check] [--all] [--root FOLDER] [area ..]

--check: only says which are missing, out of date or not finished (exit code 1)      --all: also those that are up to date
--root: the folder 'root' in a full build's work folder (default: this checkout): its LSW1 scenes are taken. Of another release of LSW1's disc than the first
(#185) only the scenes that differ get tables, <area>@<release>.lifts beside the others
In the environment: LIFTS_STATE, a folder: the work is kept there and goes on from there. LIFTS_LOG: a folder for what it says. LIFTS_ALSO: directions to take in.
LIFTS_SIMPLER=1: a state that is not finished goes on to the step that takes away what differs (liftlab.Lab.simpler()) as it is. LIFTS_GUARD: how much of the limits (1). With .8 Retake_D came to no end. Retake_F of Greatest Hits did
with .9 from the start, and then 1 from the state that was kept: with 1 all along it went in circles over one line"""
import contextlib, io, os, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT + '/LSW1-PSP/tools', ROOT + '/work/lsw1_levels/tools', HERE]


EXTRAS = 'stuff/things.gsc'                # of these only the weapon models of the extras (mk_weapons.py)


class Done(Exception): pass


RELEASE = ''
SUFFIX = {'SLUS-21083 1.01': '', 'SLUS-21083 2.00': '@gh', 'SLES-53194 1.00': '@eu'}


def release(root):
    """what the tables for the disc a build was made from have in their name ('' '@gh' '@eu'), or None: no LSW1 program there"""
    import lsw1elf; p = os.path.abspath(root) + '/LSW1-PSP/work/lsw1_SLUS_210.83.elf'
    if not os.path.isfile(p): return None
    with open(p, 'rb') as f: r = lsw1elf.RELEASES.get(lsw1elf.data_start(f.read()))
    if not r: raise SystemExit('%s: a release of LSW1 that is not known here' % p)
    return SUFFIX[r[0]]


def use_root(root):
    """also in each worker process: whose scenes, and how tables made for them are named"""
    global ROOT, RELEASE
    ROOT = os.path.abspath(root); RELEASE = release(root) or ''


def scenes():
    """[scene files]: every scene of LSW1 the installer converts, from where it takes them, the biggest first"""
    import json, lsw1_install; src = ROOT + '/LSW1-PSP/work/lsw1/'
    with open(ROOT + '/work/lsw1_levels/build/manifest.json') as h: A = [a for a in json.load(h)['areas'] if a['kind'] in ('play', 'cut')]
    L = ['%s/%s.gsc' % (a['src_dir'].lower().replace(chr(92), '/'), (a.get('lsw1_name') or a['name']).lower()) for a in A]
    L += ['levels/map/map_e/map_e.gsc', 'levels/bonus/mini_runner/mini_runner.gsc', 'stuff/vehicle_things.gsc', 'stuff/ps2_bits.gsc', EXTRAS]
    L = [src + x for x in dict.fromkeys(L + ['chars/%s/%s.gsc' % (c, c) for c in lsw1_install.VEHICLE_SCENES])]; gone = [f for f in L if not os.path.isfile(f)]
    if len(gone) == len(L): return []
    if gone: raise SystemExit('no scene file: ' + ' '.join(gone))
    return sorted(L, key=lambda f: (-os.path.getsize(f), f))


def area(f): return 'lsw1_extras' if f.endswith(EXTRAS) else os.path.basename(f)[:-4].lower()


def convert(f):
    """what gen_disp makes of the scene (its DISP chunk), as in a build"""
    import gen_disp, lsw1_install; gen_disp.gen.near = lsw1_install.scene_near(f[:-4] + '.txt', area(f))
    with contextlib.redirect_stdout(io.StringIO()):
        if not f.endswith(EXTRAS):
            with open(f, 'rb') as h: return gen_disp.gen(h.read(), os.path.basename(f), keep_names=gen_disp.force_names(f) | gen_disp.obstacle_names(f), src_path=f)[0]
        import mk_weapons, nu20
        os.chdir(ROOT + '/LSW1-PSP')
        with tempfile.TemporaryDirectory() as d: b = mk_weapons.build(f, d + '/lsw1_extras.psc')
        return next(b[p:p + s] for t, p, s in nu20.chunks(b)[0] if t == 'DISP')


# Scenes in which places are left that nothing here puts right, and the table that was looked at (lifts.mark()). Only that very table counts as up to date, and --check says each time what
# is left; one made anew, whatever is wrong with it, is not finished until someone has looked at it.
# jedi_intro: two parts that slide past each other as they move, 27 to 29 cm2 where it shows (25 count); nine more passes gained nothing
LEFT = {'jedi_intro': 'fe1164b02b1fbce6'}

# The areas that cost the most to draw with lifts, more than any place in LSW2's own levels (25,700 draws), and gungan_a, gungan_e, maul_a and bonus_a, where that could not
# be measured: their tables have to be those with as few different lifts as
# possible (liftlab.Lab.simpler()). The others got theirs before there was that step; made anew, every table goes through it.
DEAR = ('kashyyyk_d', 'kamino_d', 'retake_g', 'rescue_a', 'kamino_e', 'retake_d', 'temple_a', 'kamino_c', 'gunship_a', 'retake_b', 'temple_c', 'retake_f', 'factory_b', 'rescue_e',
        'gungan_a', 'gungan_e', 'maul_a', 'bonus_a')


def up_to_date(f):
    """'' if it is, or what is wrong: 'missing or out of date', 'not finished'"""
    s = one((f, True, False))[1]; return '' if s.startswith('up to date') or s == 'no scene' else s


def one(job):
    f, check, every = job; import liftlab, lifts
    an = area(f); got = []; t = time.time(); log = os.environ.get('LIFTS_LOG')

    def plan(*a, norm=None, name='', **k):
        P = lifts.Plan(*a, name=name, **k); key = P.print(); had = lifts.kept(name, key) is not None; end = lifts.finished(name, key) if had and (an not in DEAR or lifts.simple(name, key)) else 0; known = had and not end and LEFT.get(an) == lifts.mark(name, key)[0]
        if check or (had and (end or known) and not every): got.append('up to date' if end else 'up to date, but known to be left: %d spots, %d lines' % lifts.mark(name, key)[1:] if known else 'not finished' if had else 'missing or out of date')
        else:
            say = None
            if log: h = open(os.path.join(log, an + '.txt'), 'a' if os.environ.get('LIFTS_STATE') else 'w', buffering=1); say = lambda x: print(x, file=h)
            found, left = liftlab.work_out(P, say=say); os.makedirs(lifts.KEPT, exist_ok=True); o = os.path.join(lifts.KEPT, an + RELEASE + '.lifts')
            with open(o + '.part', 'wb') as h2: h2.write(lifts.pack(found, key, left))
            os.replace(o + '.part', o); got.append('%d spots, %d small ones, %.4f, %d lines, ' % left[:4] + ('%d clean looks' % left[4] if left[4] else 'not finished'))
        raise Done
    was, lifts.plan = lifts.plan, plan
    try: convert(f)
    except Done: pass
    except SystemExit as e: raise RuntimeError('%s: %s' % (an, e))         # as it is, it would end only this process
    finally: lifts.plan = was
    return an, got[0] if got else 'no scene', time.time() - t


def main():
    a = sys.argv[1:]; jobs = max(1, (os.cpu_count() or 2) // 2)
    if '--root' in a: k = a.index('--root'); use_root(a[k + 1]); del a[k:k + 2]
    if '--jobs' in a: k = a.index('--jobs'); jobs = int(a[k + 1]); del a[k:k + 2]
    want = [x.lower() for x in a if not x.startswith('--')]; all_ = {area(f): f for f in scenes()}; L = [f for an, f in all_.items() if not want or an in want]; bad = 0
    if not all_: print('no scenes in %s: run tools/full_build.py first (its stage lsw1 unpacks them)' % (ROOT + '/LSW1-PSP/work/lsw1')); return 1
    if set(want) - set(all_): print('no such scene:', *sorted(set(want) - set(all_))); return 1
    import full_build; full_build.fastlib()
    with ProcessPoolExecutor(jobs, max_tasks_per_child=1, initializer=use_root, initargs=(ROOT,)) as p:                 # unlike a Pool it reports a process that dies
        for x in as_completed([p.submit(one, (f, '--check' in a, '--all' in a)) for f in L]):
            an, what, t = x.result(); bad += what.startswith('missing') or what.endswith('not finished'); print('%-18s %s  (%.0f s)' % (an, what, t), flush=True)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
