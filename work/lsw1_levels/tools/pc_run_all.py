r"""PC orchestrator for the LSW1-levels mod (Windows; run on the owner's PC, never launches PPSSPP).

Run from the project root R with the PC's python:

    python work\lsw1_levels\tools\pc_run_all.py                 all steps
    python work\lsw1_levels\tools\pc_run_all.py --dry-run       print every command, run nothing, write nothing
    python work\lsw1_levels\tools\pc_run_all.py --from install  resume at a step      (name or number 1-8)
    python work\lsw1_levels\tools\pc_run_all.py --only build    one step
    python work\lsw1_levels\tools\pc_run_all.py --keep-going    do not stop at the first failing step

Steps: 1 preflight  2 manifest  3 chars  4 install  5 addfiles  6 build  7 verify  8 assemble
(details, expected durations and what to report back: work\lsw1_levels\notes\PC_RUN.md)

Writes only: work\lsw1_levels\build\** (incl. build\logs\<NN_step>.log, summary.txt, summary.json),
work\inject\out_lsw1 (build_lsw1.sh), and the NEW folder work\testgame\LSW2_LSW1_levels.
Never modifies output\, work\diner, any existing work\testgame folder or the input pspdat.dat.
Every path below is relative to R.
"""
import os, sys, re, json, glob, time, shutil, argparse, signal, subprocess, threading, hashlib, ctypes

R = os.getcwd()
L1 = os.path.join('work', 'lsw1_levels')
BUILD = os.path.join(L1, 'build')
LOGS = os.path.join(BUILD, 'logs')
PSP = 'LSW1-PSP'                                   # the LSW1-PSP checkout (steps 3/4 run with this as cwd)
UP = '..'
OUT_DIR = os.path.join('work', 'inject', 'out_lsw1')
DINER = os.path.join('work', 'diner', 'build', 'diner')
DINER_FR = os.path.join('work', 'diner', 'build', 'fr', 'pairs_fr.txt')
CHARS_OUT = os.path.join(BUILD, 'lsw1chars')
PAIRS_L1 = os.path.join(BUILD, 'pairs_lsw1.txt')
PSPDAT_OUT = os.path.join(BUILD, 'pspdat.dat')
TEST_NEW = os.path.join('work', 'testgame', 'LSW2_LSW1_levels')
TEST_TEMPLATE = os.path.join('work', 'testgame', 'LSW2_Diner_route')
ZIG = os.path.join('tools', 'zig-aarch64-macos-0.17.1', 'zig') if sys.platform == 'darwin' else os.path.join('tools', 'zig-x86_64-windows-0.17.1', 'zig.exe')
MARKER = '.pc_run_all_created'
STEPS = ['preflight', 'manifest', 'chars', 'install', 'addfiles', 'build', 'verify', 'assemble']
# default per-step timeouts, seconds (install: gen_disp over ~260 MB of .gsc, ~75 min single core)
TIMEOUT = dict(preflight=300, manifest=600, chars=3600, install=4 * 3600, addfiles=3600, build=3600, verify=900,
               assemble=3600)


def P(p):
    return os.path.join(R, p)


def show(p):
    return p


# ------------------------------------------------------------------------------------------------------------ context
class Ctx:
    def __init__(self, a):
        self.a = a
        self.dry = a.dry_run
        self.warnings = []
        self.env = dict(os.environ)
        self.ffmpeg = None
        self.atrac = None
        self.sh = None                              # argv prefix for the shell, e.g. ['C:\\...\\sh.exe'] or ['busybox','sh']
        self.base = None                            # input pspdat.dat
        self.lists = []                             # ordered pair lists for add_files (before ours)
        self.log = None
        self.step = None

    def say(self, m=''):
        print(m, flush=True)
        if self.log: self.log.write(m + '\n'); self.log.flush()

    def warn(self, m):
        self.warnings.append('[%s] %s' % (self.step, m)); self.say('WARNING: ' + m)

    def run(self, cmd, cwd=None, timeout=None, env=None):
        """Run cmd (argv list); output is teed to the console and the step log. Returns rc (124 = timeout)."""
        shown = ' '.join('"%s"' % c if ' ' in c else c for c in cmd)
        self.say('$ %s%s' % (('(cwd %s) ' % cwd) if cwd else '', shown))
        if self.dry: return 0
        try:
            p = subprocess.Popen(cmd, cwd=os.path.join(R, cwd) if cwd else R, env=env or self.env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)      # a group of its own (not on Windows): kill() ends all of it
        except OSError as e:
            self.say('cannot start: %s' % e); return 127
        timed = []

        def kill():
            timed.append(1)
            try:
                if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True)
                else: os.killpg(p.pid, signal.SIGKILL)
            except Exception: pass
        t = threading.Timer(timeout, kill) if timeout else None
        if t: t.start()
        try:
            for raw in iter(p.stdout.readline, b''):
                line = raw.decode('utf-8', 'replace').rstrip('\r\n')
                print(line, flush=True)
                if self.log: self.log.write(line + '\n'); self.log.flush()
            rc = p.wait()
        except BaseException: kill(); raise              # Ctrl-C does not reach that group
        finally:
            if t: t.cancel()
        if timed:
            self.say('TIMEOUT after %ds, process killed' % timeout); return 124
        self.say('-> rc %d' % rc)
        return rc


def ram_gb():
    try:
        class MS(ctypes.Structure):
            _fields_ = [('l', ctypes.c_ulong), ('ml', ctypes.c_ulong), ('tp', ctypes.c_ulonglong), ('ap', ctypes.c_ulonglong),
                        ('tpf', ctypes.c_ulonglong), ('apf', ctypes.c_ulonglong), ('tv', ctypes.c_ulonglong),
                        ('av', ctypes.c_ulonglong), ('ae', ctypes.c_ulonglong)]
        m = MS(); m.l = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.tp / 2 ** 30
    except Exception:
        try:
            return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2 ** 30
        except Exception:
            return 0


def auto_jobs():
    cpu = os.cpu_count() or 1; g = ram_gb()
    # B.md: ~1-2 GB per gen_disp worker -> leave headroom
    return max(1, min(cpu, int(g // 2.5) if g else 4, 8))


def read_pairs(path):
    out = []
    for ln in open(path, encoding='utf-8', errors='replace'):
        ln = ln.strip()
        if ln and '=' in ln:
            k, _, v = ln.partition('=')
            out.append((k, v))
    return out


def present(rel):
    p = P(rel)
    if os.path.isdir(p): return '%s [dir]' % rel
    if os.path.isfile(p): return '%s [%.1f MB]' % (rel, os.path.getsize(p) / 2 ** 20)
    return '%s [MISSING]' % rel


def find_tools(c):
    # ffmpeg / atracdenc for the audio steps (cutaudio.py reads env FFMPEG / ATRACDENC)
    f = os.environ.get('FFMPEG')
    if not (f and (os.path.isfile(f) or shutil.which(f))):
        f = shutil.which('ffmpeg')
    if not f:
        for pat in (os.path.join('tools', 'downloads', '**', 'ffmpeg.exe'), os.path.join('tools', '**', 'ffmpeg.exe')):
            h = glob.glob(P(pat), recursive=True)
            if h: f = h[0]; break
    a = os.environ.get('ATRACDENC')
    if not (a and os.path.isfile(a)):
        a = None
        for rel in (os.path.join('tools', 'atracdenc_build', 'build', 'atracdenc.exe'),
                    os.path.join(PSP, 'ext', 'atracdenc', 'build', 'src', 'atracdenc.exe')):
            if os.path.isfile(P(rel)): a = P(rel); break
    c.ffmpeg, c.atrac = f, a
    if f: c.env['FFMPEG'] = f
    if a: c.env['ATRACDENC'] = a


def find_sh(c):
    if c.a.sh:
        return [c.a.sh]
    s = os.environ.get('SH') or shutil.which('sh')
    if s: return [s]
    git = shutil.which('git')
    cands = []
    if git:
        root = os.path.dirname(os.path.dirname(git))
        cands += [os.path.join(root, 'bin', 'sh.exe'), os.path.join(root, 'usr', 'bin', 'sh.exe')]
    for pf in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), os.environ.get('LOCALAPPDATA')):
        if pf:
            cands += [os.path.join(pf, 'Git', 'bin', 'sh.exe'), os.path.join(pf, 'Git', 'usr', 'bin', 'sh.exe'),
                      os.path.join(pf, 'Programs', 'Git', 'bin', 'sh.exe')]
    for x in cands:
        if os.path.isfile(x): return [x]
    b = shutil.which('busybox') or shutil.which('busybox64') or shutil.which('busybox.exe')
    if b: return [b, 'sh']
    return None


def shell_env(c):
    """PATH for build_lsw1.sh: it calls plain `python`, grep, awk, paste, dirname, cat, cp."""
    e = dict(c.env)
    add = [os.path.dirname(os.path.abspath(sys.executable))]
    if c.sh and os.path.isabs(c.sh[0]):
        d = os.path.dirname(c.sh[0]); add += [d, os.path.join(d, '..', 'usr', 'bin'), os.path.join(d, '..', '..', 'usr', 'bin')]
    e['PATH'] = os.pathsep.join([x for x in add if os.path.isdir(x)] + [e.get('PATH', '')])
    return e


# ---------------------------------------------------------------------------------------------------------- 1 preflight
def pick_bridge(c):
    if c.a.bridge_pairs: return c.a.bridge_pairs
    cands = glob.glob(P(os.path.join('work', 'diner', 'build', 'bridge*', '**', 'pairs*.txt')), recursive=True) + \
        glob.glob(P(os.path.join('work', 'diner', 'build', 'walkway*', '**', 'pairs*.txt')), recursive=True)
    cands = sorted(set(os.path.relpath(x, R) for x in cands))
    if not cands: return None

    def score(x):
        l = x.lower()
        return (('vis' in l) * 2 + ('walkway' in l) - ('dataonly' in l) * 5 - ('nodraws' in l) * 5, os.path.getmtime(P(x)))
    best = max(cands, key=score)
    if len(cands) > 1:
        c.warn('several bridge pair lists found, using %s (override with --bridge-pairs). Candidates: %s' % (best, ', '.join(cands)))
    return best


def step_preflight(c):
    ok = True

    def need(rel, what, fatal=True, kind='any'):
        nonlocal ok
        p = P(rel); e = os.path.isdir(p) if kind == 'dir' else os.path.exists(p)
        c.say('  %-4s %s  (%s)' % ('ok' if e else 'MISS', rel, what))
        if not e:
            if fatal: ok = False
            else: c.warn('missing (non-fatal): %s - %s' % (rel, what))
        return e
    c.say('R = %s' % R)
    v = sys.version_info
    c.say('python %d.%d.%d at %s' % (v[0], v[1], v[2], sys.executable))
    if v < (3, 12): c.say('python too old (need >= 3.12)'); ok = False
    if not os.path.isdir(P(L1)): c.say('work\\lsw1_levels not found: run from R'); ok = False
    try:
        import numpy; c.say('  ok   numpy %s (gen_disp)' % numpy.__version__)
    except Exception as e:
        c.say('  MISS numpy (needed by gen_disp): %s' % e); ok = False
    c.say('inputs:')
    need(os.path.join(PSP, 'work', 'lsw1'), 'LSW1 extract', kind='dir')
    need(os.path.join(PSP, 'work', 'lsw2psp'), 'LSW2 PSP extract', kind='dir')
    need(os.path.join(PSP, 'work', 'lsw1_SLUS_210.83.elf'), 'LSW1 PS2 ELF (manifest, install)')
    need(os.path.join(PSP, 'work', 'lsw2psp', 'stuff', 'text', 'english.txt'), 'LSW2 english text (manifest --text)')
    need(os.path.join('work', 'inject', 'in', 'BOOT.BIN'), 'LSW2 BOOT.BIN (manifest, build)')
    need(os.path.join(PSP, 'build', 'lsw2_disc_audio.json'), 'else lsw1_install wants an ISO + pycdlib')
    need(os.path.join(PSP, 'work', 'lsw2ps2'), 'LSW2 PS2 chars (E1 copies re-bind)', fatal=False, kind='dir')
    need(os.path.join(PSP, 'build', 'musicaudio'), 'LSW1 music .at3 (cutaudio.py --music)', fatal=False, kind='dir')
    for t in ('ttdat.py', 'install_lsw1_levels.py', 'install_lsw1_native.py', 'gen_disp.py', 'cutaudio.py'):
        need(os.path.join(PSP, 'tools', t), 'LSW1-PSP tool')
    need(os.path.join('work', 'diner', 'tools', 'add_files.py'), 'archive adder')
    need(os.path.join('tools', 'inject.py'), 'injector')
    need(os.path.join(L1, 'build_lsw1.sh'), 'build script')
    for t in ('lsw1_manifest', 'lsw1_chars_install', 'lsw1_install', 'verify_tables', 'post_chars'):
        need(os.path.join(L1, 'tools', t + '.py'), 'our tool')
    # Diner outputs
    c.say('Diner outputs (work\\diner is read only):')
    need(os.path.join(DINER, 'chars.json'), 'Diner chars')
    need(os.path.join(DINER, 'audio_files.txt'), 'Diner loose audio list')
    need(os.path.join(PSP, 'build', 'lsw1native', 'pairs.txt'), 'diner_chars.py output read by lsw1_chars_install')
    # zig
    need(ZIG, 'zig 0.17.1 for inject.py')
    # base pspdat
    if c.a.diner_archive:
        c.base = c.a.diner_archive
        need(c.base, 'finished Diner archive used as base (--diner-archive): Diner pair lists are skipped')
        c.lists = []
    else:
        base = c.a.base
        if not base:
            # README: step 4 uses "<pspdat.dat>" = the BH release pspdat that LSW1-PSP\work\lsw2psp was extracted from
            base = os.path.join(PSP, 'work', 'lsw2_pspdat.dat')
        c.base = base
        need(base, 'base pspdat.dat (BH release archive; the Diner archives were built from it)')
        rel = glob.glob(P(os.path.join('output', '**', 'pspdat.dat')), recursive=True)
        if os.path.isfile(P(base)):
            sz = os.path.getsize(P(base))
            same = [os.path.relpath(x, R) for x in rel if os.path.getsize(x) == sz]
            c.say('  base size %d; output\\**\\pspdat.dat candidates: %s; same size: %s'
                  % (sz, len(rel), ', '.join(same) or 'none'))
            if rel and not same:
                c.warn('base pspdat.dat has a different size than every output\\**\\pspdat.dat; confirm it is the BH release '
                       'archive the Diner used (or pass --base / --diner-archive)')
        lists = []
        for rel_, what, fatal in ((os.path.join(DINER, 'pairs_chars.txt'), 'Diner chars (superseded by ours, kept first)', False),
                                  (DINER_FR, 'Free-roam Mos Eisley data', True),
                                  (None, 'bridge/walkway data', True),
                                  (os.path.join(DINER, 'pairs_diner.txt'), 'Diner area 59 files', True)):
            if rel_ is None:
                rel_ = pick_bridge(c)
                if rel_ is None:
                    c.say('  MISS bridge pair list (work\\diner\\build\\bridge*\\pairs*.txt); pass --bridge-pairs or --diner-archive')
                    ok = False
                    if c.dry: lists.append(os.path.join('work', 'diner', 'build', 'bridge<N>', 'pairs_<variant>.txt'))
                    continue
            if need(rel_, what, fatal=fatal) or c.dry: lists.append(rel_)
        c.lists = lists
    # tools
    find_tools(c)
    c.say('audio tools: ffmpeg=%s  atracdenc=%s' % (c.ffmpeg or 'NOT FOUND', c.atrac or 'NOT FOUND'))
    if not (c.ffmpeg and c.atrac):
        c.warn('ffmpeg/atracdenc missing: step install runs WITHOUT --cutaudio (cutscene audio tracks not converted)')
    c.sh = find_sh(c)
    c.say('sh: %s' % (' '.join(c.sh) if c.sh else 'NOT FOUND'))
    if not c.sh:
        c.say('  need Git Bash (C:\\Program Files\\Git\\bin\\sh.exe), busybox or --sh PATH to run build_lsw1.sh'); ok = False
    # disk
    free = shutil.disk_usage(R).free / 2 ** 30
    c.say('free disk on R: %.1f GB' % free)
    if free < 15: c.say('  less than 15 GB free'); ok = False
    elif free < 40: c.warn('only %.1f GB free (install output + new test folder copy can need ~20-30 GB)' % free)
    c.say('cpu %s, ram %.1f GB, --jobs auto -> %d' % (os.cpu_count(), ram_gb(), auto_jobs()))
    t = P(TEST_TEMPLATE)
    if not os.path.isdir(t): c.say('  MISS test template folder %s (step 8)' % TEST_TEMPLATE); ok = False
    if os.path.exists(P(TEST_NEW)) and not os.path.exists(os.path.join(P(TEST_NEW), MARKER)):
        c.say('  %s exists and was not created by this script: step 8 will refuse' % TEST_NEW); ok = False
    if not ok and c.dry:
        c.say('(dry-run: preflight failures reported but ignored)'); return 0
    return 0 if ok else 1


def prep(c):
    """Re-derive what preflight found when a later step runs alone (--only / --from)."""
    if c.base is not None: return
    c.log_off = True
    saved = (c.log, c.warnings[:])
    c.log = None
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        step_preflight(c)
    c.log, c.warnings = saved


# ------------------------------------------------------------------------------------------------------------- 2 manifest
def step_manifest(c):
    cmd = [sys.executable, '-I', os.path.join(L1, 'tools', 'lsw1_manifest.py'), '--text',
           os.path.join(PSP, 'work', 'lsw2psp', 'stuff', 'text', 'english.txt')]
    return c.run(cmd, timeout=c.t)


# --------------------------------------------------------------------------------------------------------------- 3 chars
def step_chars(c):
    out = os.path.join(UP, CHARS_OUT)
    return c.run([sys.executable, os.path.join(UP, L1, 'tools', 'lsw1_chars_install.py'), out], cwd=PSP, timeout=c.t,
                 env=c.env)


# -------------------------------------------------------------------------------------------------------------- 4 install
def chars_fpk():
    pl = P(os.path.join(CHARS_OUT, 'pairs_chars.txt'))
    if os.path.isfile(pl):
        for k, v in read_pairs(pl):
            if k.replace('/', '\\').lower() == 'chars\\charstxt.fpk': return v
    return None


def step_install(c):
    prep(c)
    cmd = [sys.executable, '-I', os.path.join(UP, L1, 'tools', 'lsw1_install.py'), '--diner', os.path.join(UP, DINER),
           '--jobs', str(c.a.jobs if c.a.jobs not in (None, 'auto') else auto_jobs())]
    f = chars_fpk()
    if f: cmd += ['--chars-fpk', f]
    elif not c.dry: c.warn('no chars\\charstxt.fpk found in %s\\pairs_chars.txt (step chars not run?)' % CHARS_OUT)
    else: cmd += ['--chars-fpk', '<from %s\\pairs_chars.txt>' % CHARS_OUT]
    adds = sorted(glob.glob(P(os.path.join(CHARS_OUT, 'text*.json')))) + sorted(glob.glob(P(os.path.join(L1, 'src', 'text*.json')))) + [P(x) for x in c.a.text_add]   # src/text*.json: texts that belong to port code (status menu)
    if adds: cmd += ['--text-add'] + adds
    elif not c.dry: c.say('(no --text-add json: step chars writes none; LSW1 character names come from the registry)')
    if c.ffmpeg and c.atrac: cmd.append('--cutaudio')
    return c.run(cmd, cwd=PSP, timeout=c.t, env=c.env)


# ------------------------------------------------------------------------------------------------------------ 5 addfiles
def step_addfiles(c):
    prep(c)
    lists = list(c.lists)
    ours_chars = os.path.join(CHARS_OUT, 'pairs_chars.txt')
    # hub scripts edited from the base archive: no ambient NPCs in the bounty-hunter / boss-door room (hub_ambient.py)
    hubai = os.path.join(BUILD, 'hubai'); pairs_hubai = os.path.join(hubai, 'pairs_hubai.txt')
    if not c.dry:
        rc = c.run([sys.executable, os.path.join(L1, 'tools', 'hub_ambient.py'), c.base, hubai] +
                   [P(x) for x in lists + [PAIRS_L1] if os.path.isfile(P(x))], timeout=300)   # pair lists: accepted, no longer used (#63)
        if rc: return rc
    order = lists + [ours_chars, PAIRS_L1, pairs_hubai]   # Diner lists first, our chars, pairs_lsw1.txt (patched Diner txt), hub scripts
    miss = [x for x in order if not os.path.isfile(P(x))]
    for x in order: c.say('  list: %s%s' % (x, '' if os.path.isfile(P(x)) else '  [MISSING]'))
    if miss and not c.dry:
        c.say('missing pair lists: %s' % ', '.join(miss)); return 1
    if not c.dry:
        bad = 0; n = 0
        for x in order:
            for k, v in read_pairs(P(x)):
                n += 1
                if v != '-' and not os.path.isfile(v if os.path.isabs(v) else P(v)):
                    bad += 1
                    if bad <= 15: c.say('  missing file: %s (%s) <- %s' % (v, k, x))
        c.say('%d pair lines checked, %d point at a missing file' % (n, bad))
        if bad: return 1
    base = c.base
    if not c.dry:
        if os.path.abspath(P(base)) == os.path.abspath(P(PSPDAT_OUT)): c.say('base == output'); return 1
        if os.path.exists(P(PSPDAT_OUT)): os.remove(P(PSPDAT_OUT))
    cmd = [sys.executable, os.path.join('work', 'diner', 'tools', 'add_files.py'), base, PSPDAT_OUT] + ['@' + x for x in order]
    rc = c.run(cmd, timeout=c.t)
    if rc or c.dry: return rc
    # read back: every pairs_lsw1 name must be in the new archive
    try:
        sys.path.insert(0, P(os.path.join(PSP, 'tools')))
        from ttdat import TTDat
        d = TTDat(P(PSPDAT_OUT))
        have = set(d.files)
        want = [k.replace('\\', '/').lower() for k, v in read_pairs(P(PAIRS_L1)) if v != '-']
        miss = [k for k in want if k not in have]
        c.say('read-back: %d files in archive, %d of %d pairs_lsw1 names present' % (len(have), len(want) - len(miss), len(want)))
        for k in miss[:15]: c.say('  not in archive: ' + k)
        return 1 if miss else 0
    except Exception as e:
        c.warn('archive read-back skipped: %r' % (e,)); return 0


# --------------------------------------------------------------------------------------------------------------- 6 build
def step_build(c):
    prep(c)
    if not c.sh:
        c.say('no sh found'); return 1
    if not c.dry and not os.path.isfile(P(ZIG)): c.say('zig missing: ' + ZIG); return 1
    env = shell_env(c)
    env.setdefault('LSW1_OUT', OUT_DIR.replace('\\', '/'))
    return c.run(c.sh + [os.path.join(L1, 'build_lsw1.sh').replace('\\', '/')], timeout=c.t, env=env)


# -------------------------------------------------------------------------------------------------------------- 7 verify
def step_verify(c):
    eb = os.path.join(OUT_DIR, 'EBOOT.BIN'); bo = os.path.join('work', 'inject', 'in', 'BOOT.BIN')
    if not c.dry and not os.path.isfile(P(eb)): c.say('no EBOOT: run step build'); return 1
    rcs = []
    rcs.append(c.run([sys.executable, '-I', os.path.join(L1, 'tools', 'verify_tables.py'), bo, eb], timeout=c.t))
    rcs.append(c.run([sys.executable, '-I', os.path.join(L1, 'tools', 'post_chars.py'), '--check', eb], timeout=c.t))
    rcs.append(c.run([sys.executable, '-I', os.path.join(L1, 'tools', 'post_ptl.py'), '--check', eb], timeout=c.t))
    rcs.append(c.run([sys.executable, '-I', os.path.join(L1, 'tools', 'post_partner.py'), '--check', eb], timeout=c.t))
    rcs.append(c.run([sys.executable, '-I', os.path.join(L1, 'tools', 'post_pool.py'), '--check', eb], timeout=c.t))
    rcs.append(c.run([sys.executable, '-I', os.path.join(L1, 'tools', 'post_noname.py'), '--check', eb], timeout=c.t))
    # opcode scan of the whole EBOOT is done by inject.py during the build ("RESULT: all checks passed", see build log)
    if not c.dry:
        bl = P(os.path.join(LOGS, '06_build.log'))
        if os.path.isfile(bl):
            t = open(bl, encoding='utf-8', errors='replace').read()
            good = 'all checks passed' in t
            c.say('build log %s: inject.py "all checks passed": %s' % ('06_build.log', 'yes' if good else 'NOT FOUND'))
            if not good: rcs.append(1)
        else:
            c.warn('06_build.log not present (build run in an earlier session?): inject.py result not re-checked')
    return 1 if any(rcs) else 0


# ------------------------------------------------------------------------------------------------------------ 8 assemble
def sha(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def step_assemble(c):
    prep(c)
    src, dst = P(TEST_TEMPLATE), P(TEST_NEW)
    eb, pd = P(os.path.join(OUT_DIR, 'EBOOT.BIN')), P(PSPDAT_OUT)
    c.say('template : %s (read only)' % TEST_TEMPLATE)
    c.say('new      : %s' % TEST_NEW)
    c.say('EBOOT    : %s' % os.path.join(OUT_DIR, 'EBOOT.BIN'))
    c.say('pspdat   : %s' % PSPDAT_OUT)
    auds = [os.path.join(DINER, 'audio_files.txt'), os.path.join(BUILD, 'lsw1', 'audio_files.txt')]
    c.say('loose audio lists: ' + ', '.join(auds))
    if c.dry: c.say('(dry-run: nothing copied)'); return 0
    if os.path.abspath(dst) == os.path.abspath(src): c.say('refusing: destination is the template'); return 1
    for f in (eb, pd, src):
        if not os.path.exists(f): c.say('missing: ' + f); return 1
    if os.path.exists(dst):
        if not os.path.exists(os.path.join(dst, MARKER)): c.say('refusing: %s exists and is not ours' % TEST_NEW); return 1
        shutil.rmtree(dst)                         # our own earlier copy: rebuild from scratch (idempotent)
    # locate the files to replace in the template (relative paths), skip copying them
    rel_eb, rel_boot, rel_pd = [], [], []
    for dp, dn, fn in os.walk(src):
        for f in fn:
            r = os.path.relpath(os.path.join(dp, f), src)
            if 'update' in [p.lower() for p in r.split(os.sep)[:-1]]: continue   # disc firmware updater: never ours
            if f.lower() == 'eboot.bin': rel_eb.append(r)
            elif f.lower() == 'boot.bin': rel_boot.append(r)
            elif f.lower() == 'pspdat.dat': rel_pd.append(r)
    c.say('template: EBOOT %s  BOOT.BIN %s  pspdat %s' % (rel_eb, rel_boot, rel_pd))
    if not rel_eb or not rel_pd: c.say('template lacks EBOOT.BIN or pspdat.dat'); return 1
    skip = {x.lower() for x in rel_eb + rel_boot + rel_pd}

    def ign(d, names):
        rd = os.path.relpath(d, src)
        return [n for n in names if os.path.normpath(os.path.join(rd, n)).lower() in skip]
    shutil.copytree(src, dst, ignore=ign)
    open(os.path.join(dst, MARKER), 'w').write('created by pc_run_all.py %s\n' % time.ctime())
    # template BOOT.BIN: if it equalled its EBOOT.BIN (the Diner folders hold the same build twice) replace it too
    tb = {}
    for r in rel_boot:
        sib = [e for e in rel_eb if os.path.dirname(e) == os.path.dirname(r)]
        same = bool(sib) and sha(os.path.join(src, r)) == sha(os.path.join(src, sib[0]))
        tb[r] = same
        if not same: c.warn('template %s differs from its EBOOT.BIN: copied unchanged, NOT replaced' % r)
    for r in rel_eb:
        os.makedirs(os.path.dirname(os.path.join(dst, r)), exist_ok=True); shutil.copy2(eb, os.path.join(dst, r))
    for r, same in tb.items():
        shutil.copy2(eb if same else os.path.join(src, r), os.path.join(dst, r))
    for r in rel_pd:
        os.makedirs(os.path.dirname(os.path.join(dst, r)), exist_ok=True); shutil.copy2(pd, os.path.join(dst, r))
    # loose audio -> PSP_GAME\USRDIR\<name>
    usr = [os.path.join(dp, d) for dp, dn, fn in os.walk(dst) for d in dn if d.lower() == 'usrdir']
    if not usr: c.say('no USRDIR in the new folder'); return 1
    usr = usr[0]; n = miss = 0; seen = {}
    for lst in auds:
        if not os.path.isfile(P(lst)): c.warn('audio list missing: ' + lst); continue
        for k, v in read_pairs(P(lst)): seen[k.replace('\\', '/')] = v        # later list wins
    for k, v in sorted(seen.items()):
        sp = v if os.path.isabs(v) else P(v)
        if not os.path.isfile(sp) and not os.path.isabs(v):
            sp = P(os.path.join(PSP, v))     # lsw1_install runs in LSW1-PSP: its audio list is relative to that folder
        if not os.path.isfile(sp):
            miss += 1; c.warn('audio source missing: %s (%s)' % (v, k)); continue
        d = os.path.join(usr, *k.split('/')); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(sp, d); n += 1
    c.say('loose audio: %d copied, %d missing (USRDIR = %s)' % (n, miss, os.path.relpath(usr, R)))
    # verify
    ok = all(sha(os.path.join(dst, r)) == sha(eb) for r in rel_eb) and all(sha(os.path.join(dst, r)) == sha(pd) for r in rel_pd)
    c.say('hashes: EBOOT %s  pspdat %s  -> %s' % (sha(eb)[:8], sha(pd)[:8], 'verified' if ok else 'MISMATCH'))
    c.say('NOT launching PPSSPP. Open %s manually.' % TEST_NEW)
    return 0 if ok else 1


# ---------------------------------------------------------------------------------------------------------------- driver
KEYS = dict(
    preflight=[],
    manifest=[os.path.join(BUILD, 'manifest.json')],
    chars=[os.path.join(CHARS_OUT, x) for x in ('pairs_chars.txt', 'chars.json', 'report.json')],
    install=[PAIRS_L1, os.path.join(BUILD, 'area_caps.json'), os.path.join(BUILD, 'lsw1', 'audio_files.txt'),
             os.path.join(BUILD, 'lsw1', 'report.json'), os.path.join(BUILD, 'lsw1', 'text_add.json'),
             os.path.join(BUILD, 'lsw1', 'files')],
    addfiles=[PSPDAT_OUT],
    build=[os.path.join(OUT_DIR, x) for x in ('EBOOT.BIN', 'BOOT.BIN', 'blob_symbols.txt')],
    verify=[],
    assemble=[os.path.join(TEST_NEW, MARKER)],
)
FUNCS = dict(preflight=step_preflight, manifest=step_manifest, chars=step_chars, install=step_install,
             addfiles=step_addfiles, build=step_build, verify=step_verify, assemble=step_assemble)


def resolve(x):
    if x.isdigit() and 1 <= int(x) <= len(STEPS): return STEPS[int(x) - 1]
    if x in STEPS: return x
    raise SystemExit('unknown step %r (steps: %s)' % (x, ', '.join('%d %s' % (i + 1, s) for i, s in enumerate(STEPS))))


def main():
    global R
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry-run', action='store_true', help='print the commands, run and write nothing')
    ap.add_argument('--keep-going', action='store_true', help='continue after a failing step')
    ap.add_argument('--from', dest='frm', help='start at this step (name or 1-8)')
    ap.add_argument('--only', help='run just this step')
    ap.add_argument('--jobs', default='auto', help='gen_disp workers for lsw1_install (default auto from cpu/ram)')
    ap.add_argument('--timeout-scale', type=float, default=1.0, help='multiply every step timeout')
    ap.add_argument('--base', help='input pspdat.dat (default LSW1-PSP\\work\\lsw2_pspdat.dat)')
    ap.add_argument('--diner-archive', help='use a finished Diner archive as base instead of the Diner pair lists')
    ap.add_argument('--bridge-pairs', help='the Diner bridge/walkway pair list (default: auto-detected)')
    ap.add_argument('--text-add', nargs='*', default=[], help='extra text json for lsw1_install')
    ap.add_argument('--sh', help='path of sh.exe (Git Bash / busybox) for build_lsw1.sh')
    a = ap.parse_args()
    if not os.path.isdir(os.path.join(R, L1)):               # allow running from elsewhere: R = script dir/../../..
        R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
        os.chdir(R)
    c = Ctx(a)
    todo = STEPS
    if a.only: todo = [resolve(a.only)]
    elif a.frm: todo = STEPS[STEPS.index(resolve(a.frm)):]
    if not a.dry_run: os.makedirs(P(LOGS), exist_ok=True)
    sj = P(os.path.join(LOGS, 'summary.json'))
    prev = {}
    if not a.dry_run and os.path.isfile(sj):
        try: prev = json.load(open(sj))
        except Exception: prev = {}
    results = dict(prev)
    # later steps need what preflight derives; always compute it quietly if preflight itself is not selected
    stop = False
    for s in todo:
        i = STEPS.index(s) + 1
        c.step = s; c.t = int(TIMEOUT[s] * a.timeout_scale)
        if stop:
            results[s] = dict(step=s, rc=None, secs=0, note='skipped (earlier failure)'); continue
        logp = os.path.join(LOGS, '%02d_%s.log' % (i, s))
        c.log = None if a.dry_run else open(P(logp), 'w', encoding='utf-8')
        c.say('=' * 78); c.say('STEP %d: %s   (timeout %ds)%s' % (i, s, c.t, '  [dry-run]' if a.dry_run else ''))
        t0 = time.time()
        try:
            rc = FUNCS[s](c)
        except SystemExit as e:
            rc = 1; c.say('exit: %s' % e)
        except Exception as e:
            import traceback
            rc = 1; c.say(traceback.format_exc())
        secs = time.time() - t0
        if c.log: c.log.close(); c.log = None
        results[s] = dict(step=s, rc=rc, secs=round(secs, 1), when=time.strftime('%Y-%m-%d %H:%M:%S'),
                          log=logp, files=[present(x) for x in KEYS[s]])
        if rc and not a.keep_going and not a.dry_run:
            stop = True
        if a.dry_run and not rc is None and rc and s == 'preflight': pass
    # summary
    L = ['LSW1 levels PC run   R=%s   %s%s' % (R, time.strftime('%Y-%m-%d %H:%M:%S'), '   [DRY RUN]' if a.dry_run else ''),
         '%-3s %-10s %-6s %9s  %s' % ('#', 'step', 'rc', 'seconds', 'key output files / note')]
    for k, s in enumerate(STEPS, 1):
        r = results.get(s)
        if not r: L.append('%-3d %-10s %-6s %9s' % (k, s, '-', '-')); continue
        files = r.get('files') or []
        L.append('%-3d %-10s %-6s %9s  %s' % (k, s, 'skip' if r['rc'] is None else r['rc'],
                                             '%.1f' % r['secs'], r.get('note', '') or (files[0] if files else '')))
        for f in files[1:]: L.append('%-31s%s' % ('', f))
    if c.warnings:
        L.append('warnings:'); L += ['  ' + w for w in c.warnings]
    L.append('logs: %s' % LOGS)
    bad = [s for s in todo if results.get(s, {}).get('rc')]
    L.append('RESULT: %s' % ('FAILED at ' + ', '.join(bad) if bad else 'all selected steps OK'))
    txt = '\n'.join(L)
    print('\n' + txt)
    if not a.dry_run:
        open(P(os.path.join(LOGS, 'summary.txt')), 'w', encoding='utf-8').write(txt + '\n')
        json.dump(results, open(sj, 'w'), indent=1)
    sys.exit(1 if bad and not a.dry_run else 0)


class Ended(BaseException): """told to end: not a step that failed, main() goes on after one of those (--keep-going)"""


def ended(n, _frame):
    for s in ('SIGHUP', 'SIGTERM'):                 # another one right behind it would interrupt the ending of the step
        if hasattr(signal, s): signal.signal(getattr(signal, s), signal.SIG_IGN)
    raise Ended(n)


if __name__ == '__main__':
    for s in ('SIGHUP', 'SIGTERM'):                   # the terminal is closed, the Setup is closed: as Ctrl-C, Ctx.run ends the step's processes
        n = getattr(signal, s, None)
        if n and signal.getsignal(n) != signal.SIG_IGN: signal.signal(n, ended)      # ignored: started with nohup
    try: main()
    except Ended as e: sys.exit(128 + e.args[0])
