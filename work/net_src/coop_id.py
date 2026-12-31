"""coop_id.py: three characters 0-9A-Z that name this version's co-op lobby (net_delay.c net_lobby_name), from everything in the
repository that decides what the game simulates: the injected code, what patches it, and the tools and tables that make the levels. Two builds of
the same sources meet in the lobby, others do not. Line ends do not count (a checkout may have changed them).
  python coop_id.py            prints it (build_lsw1.sh)
  python coop_id.py --check    is every file the full build stages (tools/full_build.py CODE, CODE_FILES) in here, or left out below?"""
import hashlib, os, re, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
# As tools/full_build.py, which is not there in the folder a full build works in; --check compares.
DIRS = ('LSW1-PSP/tools', 'work/diner/tools', 'work/diner/src', 'work/lsw1_levels/tools', 'work/lsw1_levels/src', 'work/bh_src', 'work/net_src', 'tools/rt')
FILES = ('work/diner/build_diner.sh', 'work/lsw1_levels/build_lsw1.sh', 'work/hubmod/levels/map/map/ai/hubpark.scp', 'tools/inject.py', 'tools/prxlayout.py',
         'tools/ttdat.py', 'tools/pspelf.py', 'tools/apply_msfix.py', 'tools/apply_power.py', 'tools/build_pspdat.py', 'tools/harness/splines.py',
         'work/lsw1_areacode/gen_vehicle_fsp.py', 'work/lsw1_levels/build/chars_lsw1.json')
# Left out, because it cannot change the course of a game (or is no part of one). In doubt a file stays in: a needless difference only keeps two versions
# apart, a missed one lets them drift apart without a word.
NOT = (
    (r'/__pycache__/|/(build|logs)/|/\.[^/]*$|\.(pyc|bak|bak_[^/]*|old|log)$', 'left there by an editor or an earlier build'),
    (r'\.(md|ps1|sh\.bak)$|/run_[^/]*\.sh$|/setlag\.py$|_(test|bench)\.py$|/tools/(check|audit)_[^/]*$|/LSW1-PSP/tools/pp\w+\.py$', 'notes, tests, tools to look into a running game'),
    (r'/net_src/(?!net_(patch|delay|stream)\.py$)[^/]*\.(py|sh)$|/net_src/net_(lagsim|trace)\.c$|/net_src/(hooks|game_syms)_trace\.txt$', 'tests; net_patch, net_delay and net_stream.py patch the game'),
    (r'/lsw1_levels/src/text_\w+\.json$', 'texts'),
    (r'/LSW1-PSP/tools/(title|legal|clut|xmb_art|pmf|cutaudio)\.py$', 'pictures and sound outside the levels'),
    (r'/LSW1-PSP/tools/(moverank|coverpatch|facesplit|refine|zfight|liftlab|lifts|exact|worldcheck)\.py$|/tools/release_data/', 'which surface is drawn over which'),
    (r'/tools/fastlib/|/LSW1-PSP/tools/(fastlib|workers)\.py$', 'the same bytes, only faster (issue #82)'),
    (r'/work/hd_tex/tools/', 'pictures; the HD build has lobbies of its own'),
    (r'/tools/(sfo|allegrex_check|mipsdis)\.py$', 'the disc\'s title; checks of the finished program'),
    (r'/lsw1_vehicle_fsp\.h$', 'made from the disc by gen_vehicle_fsp.py, not there before'),
)


def why_not(rel): return next((w for r, w in NOT if re.search(r, '/' + rel)), None)


def files(root=ROOT):
    names = [f for f in FILES if os.path.isfile(os.path.join(root, f))]
    for f in set(FILES) - set(names): print('coop_id.py: %s is not there: this build will not meet one of the whole repository' % f, file=sys.stderr)
    for d in DIRS:
        for dp, _, fn in os.walk(os.path.join(root, d)): names += [os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/') for f in fn]
    return sorted(f for f in set(names) if not why_not(f))


def coop_id(root=ROOT):
    h = hashlib.sha256()
    for f in files(root):
        with open(os.path.join(root, f), 'rb') as x: h.update(f.encode() + b'\0' + x.read().replace(b'\r', b'') + b'\0')
    n = int.from_bytes(h.digest()[:8], 'big') % (36 ** 3); s = ''
    for _ in range(3): s += '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'[n % 36]; n //= 36
    return 'ZZZ' if s in ('NT0', 'NTA') else s       # the lobbies before there was this name


def check():
    """the lists of tools/full_build.py, read as text (importing it needs more than a check should)"""
    import ast
    src = open(os.path.join(ROOT, 'tools', 'full_build.py'), encoding='utf-8').read(); L = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') in ('CODE', 'CODE_FILES'): L[n.targets[0].id] = ast.literal_eval(n.value)
    staged = set()
    for rel in L['CODE'] + L['CODE_FILES']:
        p = os.path.join(ROOT, rel)
        if os.path.isfile(p): staged.add(rel)
        for dp, _, fn in os.walk(p): staged |= {os.path.relpath(os.path.join(dp, f), ROOT).replace(os.sep, '/') for f in fn}
    mine = set(files()); lost = sorted(f for f in staged - mine if not why_not(f)); more = sorted(mine - staged)
    gone = [f for f in FILES if not os.path.isfile(os.path.join(ROOT, f))]
    print('%d files count, %d of those the full build stages do not:' % (len(mine), len(staged - mine)))
    for r, w in NOT: print('  %3d  %s' % (sum(why_not(f) == w for f in staged), w))
    print('staged but forgotten here:', lost, ' named here but not there:', gone, ' only here:', more)
    ok = not lost and not gone and not more         # (a file only here: the folder a full build works in lacks it, and that build gets another name)
    print('RESULT:', 'PASS' if ok else 'FAIL'); return 0 if ok else 1


if __name__ == '__main__': sys.exit(check() if '--check' in sys.argv else print(coop_id()))
