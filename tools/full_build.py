r"""Full build from the player's own discs: LSW2 mod (Bounty Hunters, network, ...) + Dexter's Diner + LSW1 levels
(+ optional PS2 HD textures). This is the engine of the Windows Setup.exe (the owner 2026-12-07: the whole installer
becomes an .exe). No game data is shipped: every game byte is read from the discs given here.

    python tools/full_build.py --lsw2-psp DIR --lsw2-ps2 DIR --lsw1-ps2 DIR --out DIR [--stage NAME] [--until NAME]
                               [--work DIR] [--dev] [--reference DIR]

Each disc is an extracted folder (the same ones the web installer took) or a disc image (#19, tools/discimg.py:
.iso, .cso, .chd, .cue with its .bin, or a lone .bin; the files the build reads go into <work>/discs):
  --lsw2-psp  LEGO Star Wars II PSP (ULUS-10155 v1.01): UMD_DATA.BIN + PSP_GAME
  --lsw2-ps2  LEGO Star Wars II PS2 (SLUS-21409): SLUS_214.09 + game.dat
  --lsw1-ps2  LEGO Star Wars PS2 (SLUS-21083 v1.01 or v2.00, or SLES-53194): SLUS_210.83 or SLES_531.94 + GAME.DAT

Stages (each writes <work>/stage_<name>.done; a rerun skips finished stages unless --stage restarts there):
  A discs      check each disc's serial and version (tools/discid.py), then the disc files (size + SHA-256 of the small files the build depends on)
  B base       LSW2 base mod = the released 1.0.0-rc.1 build (BH, net, ...): pspdat.dat/PARAM.SFO from deltas
  C extract    unpack what the converters read (LSW2 PSP archive, LSW1 GAME.DAT + ELF, LSW2 PS2 characters)
  ...          (Diner, audio, LSW1 levels, assemble, HD: added stage by stage, each verified against the dev build)

The staging root (<work>/root) mirrors the project layout (LSW1-PSP/, work/diner, work/lsw1_levels, tools/) so the
existing, tested scripts run unchanged; only our own code is copied into it.
--dev compiles the code with zig like the developer build; without it the EBOOT comes from the shipped delta.
--reference DIR: a previous build to compare against file by file (archives are compared by contents).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.join(sys._MEIPASS, 'code') if getattr(sys, 'frozen', False) else os.path.dirname(HERE)   # Setup.exe: the bundled code tree (was the app folder: no installer data, no scripts)
sys.path.insert(0, os.path.join(PROJ, 'LSW1-PSP', 'tools'))


def _load_ttdat():
    """LSW1-PSP/tools/ttdat.py (class TTDat) by file path: tools/ttdat.py is another module of the same name (the
    installer repo's archive script), and the frozen Setup.exe resolved `import ttdat` to that one."""
    import importlib.util
    for base in (PROJ, os.path.join(getattr(sys, '_MEIPASS', PROJ), 'code')):
        f = os.path.join(base, 'LSW1-PSP', 'tools', 'ttdat.py')
        if os.path.isfile(f):
            spec = importlib.util.spec_from_file_location('ttdat_lsw1', f); m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m); return m
    raise ImportError('LSW1-PSP/tools/ttdat.py not found')


TTDat = _load_ttdat().TTDat

# original files the build depends on (SHA-256); large archives are checked by size, then by their own TOC
DISCS = {
    'lsw2_psp': dict(title='LEGO Star Wars II PSP (ULUS-10155 v1.01)', files={
        'UMD_DATA.BIN': (48, 'cc4e20e4bf3bffdfa1e8cdc3aba55cab1f85e8036fc6dbc54216ecb546c79255'),
        'PSP_GAME/PARAM.SFO': (472, '25a8fa0a980fa0b7ca8920f823c5033604d8234b34967f864b60fe00cc93c9d3'),
        'PSP_GAME/SYSDIR/BOOT.BIN': (2961664, '605e3c2c22d7b81f1a20c5f0902c5b96265c8892f74df79540ec8db3a0690300'),
        'PSP_GAME/USRDIR/pspdat.dat': (866620696, None)}),
    'lsw2_ps2': dict(title='LEGO Star Wars II PS2 (SLUS-21409)', files={
        'SLUS_214.09': (None, None), 'game.dat': (None, None)}),
    'lsw1_ps2': dict(title='LEGO Star Wars PS2 (SLUS-21083)', files={
        'SLUS_210.83': (3170744, None), 'GAME.DAT': (605460408, None)},
        # the other releases (#185, discid.ALSO), told apart by the sizes of their files. lobby: their letter in the co-op lobby's name, in a normal
        # and in an HD build (disc_eboot())
        also=[dict(title='LEGO Star Wars PS2 Greatest Hits (SLUS-21083 v2.00)', lobby=b'GJ', files={'SLUS_210.83': (3182600, None), 'GAME.DAT': (615527160, None)}),
              dict(title='LEGO Star Wars PS2 Europe (SLES-53194)', lobby=b'EF', files={'SLES_531.94': (3170488, None), 'GAME.DAT': (607973352, None)})]),
}
STAGES = ['discs', 'base', 'extract', 'code', 'audio', 'hd', 'diner', 'lsw1', 'assemble', 'iso']
VARIANT_STAGES = STAGES[STAGES.index('hd'):]   # redone when --hd changes
CODE = ['LSW1-PSP/tools', 'work/diner/tools', 'work/diner/src', 'work/diner/build_diner.sh', 'work/lsw1_levels/tools',
        'work/lsw1_levels/src', 'work/lsw1_levels/build_lsw1.sh', 'work/bh_src', 'work/net_src', 'tools/rt',
        'work/hd_tex/tools', 'work/hubmod/levels/map/map/ai/hubpark.scp',
        'tools/release_data/lifts']                              # the depth lifts (LSW1-PSP/tools/lifts.py)
CODE_FILES = ['tools/inject.py', 'tools/prxlayout.py', 'tools/ttdat.py', 'tools/sfo.py', 'tools/pspelf.py', 'tools/apply_msfix.py',
              'tools/apply_power.py', 'tools/allegrex_check.py', 'tools/mipsdis.py', 'tools/build_pspdat.py',
              'tools/harness/splines.py',   # make_night_area.py (area C's end of area D's door back)
              'tools/fastlib/lswfast.c',
              'work/lsw1_areacode/gen_vehicle_fsp.py',
              'work/lsw1_levels/build/chars_lsw1.json']   # stable LSW1 character ids (gen_chars writes it once; never regenerate)
DINER_MUSIC = ['dexinside', 'dexinside_ambience', 'dexoutside', 'dexoutside_ambience']
EBOOT_NOT = re.compile(r'/hd_tex/|/release_data/|/tools/(check|audit)_|\.(md|ps1|sh\.bak)$|/lsw1_vehicle_fsp\.h$|LSW1-PSP/tools/(gen_disp|emit|moverank|coverpatch|facesplit'
                       r'|refine|zfight|animpose|lifts|liftlab|exact|title|legal|clut|xmb_art|pmf|cutaudio|workers|fastlib|worldcheck|pp\w+)\.py$|/net_src/\w+_(test|bench|relay)\.py$')
XMB_TITLE = 'LEGO Star Wars I+II: The Video Game'   # #139: PARAM.SFO TITLE (DISC_ID stays ULUS10155: saves, PPSSPP settings)


class BuildError(Exception):
    pass


def code_files(root=PROJ):
    """The files of CODE and CODE_FILES: what st_code() stages, a packaged Setup brings (build_setup.py) and eboot_code() looks at. Not
    the tests that lie beside the code, nor what an editor or a run left there. root: those of the
    copy there, with what an earlier build left in it"""
    names = []
    for rel in CODE + CODE_FILES:
        p = os.path.join(root, rel)
        if os.path.isfile(p): names.append(rel)
        for dp, dn, fn in os.walk(p):
            dn[:] = [d for d in dn if d not in ('__pycache__', 'build', 'logs')]
            names += [os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/') for f in fn
                      if not re.search(r'^\.|\.(pyc|bak|bak_.*|old|log)$|_test\.py$|^run_.*\.sh$|^setlag\.py$', f)]
    return sorted(set(names))


def copy_code(root):
    """These files into root, laid out as here -> how many"""
    names = code_files()
    for rel in names:
        d = os.path.join(root, rel); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(os.path.join(PROJ, rel), d)
    return len(names)


def switches():
    """What is set in the environment that changes what the converters and the compiler make"""
    return sorted(k for k in os.environ if k.startswith(('GEN_', 'MS_', 'CHAR_', 'HUB_', 'LSW1_', 'REFINE', 'TER_', 'BH_', 'NET_', 'MESH_', 'RIGID_', 'TST0_', 'FR_', 'CUTAUDIO_',
                                                              'DIAG_')) and os.environ[k])


def eboot_code(root=PROJ):
    """A fingerprint of the source the game's program (EBOOT.BIN) is made from: our code and the scripts that write its tables, not
    those that only make scenes, pictures or sound (EBOOT_NOT). tools/release_data/eboot_full.json holds the one it was made from.
    root: look at the copy of the code there"""
    h = hashlib.sha256()
    for rel in code_files(root):
        if EBOOT_NOT.search('/' + rel): continue
        with open(os.path.join(root, rel), 'rb') as f: h.update(rel.encode() + b'\0' + f.read().replace(b'\r\n', b'\n') + b'\0')
    return h.hexdigest()


FASTLIB = 'lswfast' + {'win32': '.dll', 'darwin': '.dylib'}.get(sys.platform, '.so')
_arc = {}                                         # this process' open archives


def check_release_data(rd=None):
    """Without --dev the program comes from tools/release_data/eboot_full.json: it must be made from this very source."""
    if rd is None:
        with open(os.path.join(PROJ, 'tools', 'release_data', 'eboot_full.json')) as f: rd = json.load(f)
    if rd.get('code') != eboot_code():
        raise BuildError('tools/release_data/eboot_full.json holds the game program of other source than this folder\'s: the game would not '
                         'match its data. Build with --dev (SETUP.md), or use a released version. To renew it: tools/make_release_data.py.')


def _unpack_part(job):
    """Worker: write these archive members under out (their folders are there)."""
    path, base, out, names = job
    d = _arc.get(path) or _arc.setdefault(path, TTDat(path, base))
    for nm in names:
        with open(os.path.join(out, *nm.split('/')), 'wb') as f: f.write(d.read(nm))
    return len(names)


def fastlib(log=print):
    """The C library of the converters' slow loops (tools/fastlib/lswfast.c). Setup brings it; a checkout makes it here when it
    is missing or was made from another source or with other options. Without a compiler the build runs the same loops in
    Python: hours, not minutes."""
    lib = os.path.join(PROJ, 'tools', 'fastlib', 'build', FASTLIB); src = os.path.join(PROJ, 'tools', 'fastlib', 'lswfast.c')
    opts = ['-O2', '-std=c11', '-ffp-contract=off', '-shared', '-fPIC', '-s']; made = lib + '.made'
    mac = sys.platform == 'darwin'
    zig = os.path.join(PROJ, 'tools', *(('zig-aarch64-macos-0.17.1', 'zig') if mac else ('zig-x86_64-windows-0.17.1', 'zig.exe')))
    cc = [zig, 'cc', '-target', 'aarch64-macos.12.0' if mac else 'x86_64-windows-gnu'] if os.path.isfile(zig) else \
        [shutil.which('cc')] + ['-mmacosx-version-min=12.0'] * mac if os.name != 'nt' and shutil.which('cc') else None
    if not getattr(sys, 'frozen', False) and os.environ.get('LSW_FASTLIB') is None:
        with open(src, 'rb') as f: want = hashlib.sha256(f.read() + ' '.join((cc or [])[1:] + opts).encode()).hexdigest()
        if os.path.isfile(lib) and os.path.isfile(made) and open(made).read() == want: want = None
    else: want = None
    if want:
        os.makedirs(os.path.dirname(lib), exist_ok=True); tmp = lib + '.tmp'
        p = cc and subprocess.run(cc + opts + [src, '-o', tmp], capture_output=True, text=True)
        if p and not p.returncode:
            try: os.replace(tmp, lib)
            except PermissionError: raise BuildError('%s is in use: another build is running from this folder. Wait until it has finished.' % lib)
            with open(made, 'w') as f: f.write(want)
        else:
            log('NOTE: %s was not built (%s): the build will take much longer, and depth lifts that are missing cannot be worked out' % (FASTLIB, p.stderr.strip()[-300:] if p else 'no Zig in tools'))
            if os.path.isfile(lib): os.remove(lib)               # from another source: may not match the scripts any more
    if os.path.isfile(lib): os.environ.setdefault('LSW_FASTLIB', lib)
    import fastlib as F
    if not F.lib: F.lib = F._load()
    if not F.lib and os.path.isfile(os.environ.get('LSW_FASTLIB', '')):
        log('NOTE: %s cannot be used (%s): the build will take much longer' % (os.environ['LSW_FASTLIB'], F.error))
    return bool(F.lib)


def link(src, dst):
    """dst becomes the same file as src (a hard link: no second copy of the big archives), or a copy where the drive has no
    links. For files that nothing writes into afterwards: replace them, as here."""
    if os.path.lexists(dst): os.remove(dst)
    try: os.link(src, dst)
    except OSError: shutil.copyfile(src, dst)


def copy_sha256(src, dst):
    """Copy and hash in one pass."""
    h = hashlib.sha256()
    with open(src, 'rb') as f, open(dst, 'wb') as o:
        for b in iter(lambda: f.read(1 << 22), b''): h.update(b); o.write(b)
    return h.hexdigest()


def rm_readonly(func, path, exc):
    """shutil.rmtree onerror: clear the read-only flag (disc files keep it when copied on Windows) and retry."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 24), b''): h.update(b)
    return h.hexdigest()


def find(root, rel):
    """Case-insensitive path lookup (disc folders differ in case: game.dat / GAME.DAT)."""
    cur = root
    for part in rel.replace('\\', '/').split('/'):
        if not os.path.isdir(cur): return None
        hit = next((n for n in os.listdir(cur) if n.lower() == part.lower()), None)
        if hit is None: return None
        cur = os.path.join(cur, hit)
    return cur


def inside(path, top):
    """True if path is the folder top or lies in it."""
    a, b = (os.path.normcase(os.path.realpath(p)) for p in (path, top))
    return a == b or a.startswith(b.rstrip(os.sep) + os.sep)


OS_CLUTTER = ('.DS_Store', 'Thumbs.db', 'desktop.ini')   # files the file browsers add to a folder by themselves


def check_out(out):
    """The game folder (--out) is deleted and rewritten by the assemble stage, so it must be new, empty or one this
    script made (it holds the .lsw_full_build marker). Checked before the first stage runs (#186) and again at assemble."""
    if os.path.islink(out): raise BuildError('%s is a link. --out needs a real folder for the game: give a new folder name.' % out)
    if not os.path.exists(out): return
    if not os.path.isdir(out): raise BuildError('%s is a file. --out needs a folder for the game: give a new folder name.' % out)
    if os.path.isfile(os.path.join(out, '.lsw_full_build')): return
    if not [n for n in os.listdir(out) if not (n in OS_CLUTTER and os.path.isfile(os.path.join(out, n)))]: return   # made in Finder or Explorer: empty
    raise BuildError('%s already has files in it that this build did not make, and the build would delete them. '
                     'Give --out a new folder name (it is created), or an empty folder.' % out)


def release(k, size):
    """which of DISCS[k]'s releases a disc is, by its program file: the one of which it is there with the right size, else the first one of which
    it is there, else the first. size(name): a file's size on the disc, None: it is not there"""
    L = [DISCS[k]] + DISCS[k].get('also', []); prog = lambda d: next(iter(d['files']))
    return next((d for d in L if size(prog(d)) is not None and size(prog(d)) == d['files'][prog(d)][0]), next((d for d in L if size(prog(d)) is not None), L[0]))


def folder_size(root):
    def size(rel): p = find(root, rel); return os.path.getsize(p) if p else None
    return size


class Build:
    def __init__(self, a, log=print, progress=None):
        self.a = a; self.log = log; self.progress = progress or (lambda frac, text: None)
        self.work = os.path.abspath(a.work or os.path.join(a.out, '..', 'lsw_build_tmp'))
        self.root = os.path.join(self.work, 'root')
        self.discs = {k: os.path.abspath(v) for k, v in (('lsw2_psp', a.lsw2_psp), ('lsw2_ps2', a.lsw2_ps2), ('lsw1_ps2', a.lsw1_ps2))}
        self.images = {k: p for k, p in self.discs.items() if os.path.isfile(p)}   # #19: a disc image, read by read_images
        for k in self.images: self.discs[k] = os.path.join(self.work, 'discs', k)

    def done(self, st):
        p = os.path.join(self.work, 'stage_%s.done' % st)
        if not os.path.isfile(p): return False
        if st in VARIANT_STAGES and bool(json.load(open(p)).get('hd')) != bool(getattr(self.a, 'hd', False)): return False
        return True

    def mark(self, st, info):
        info = dict(info, t=time.strftime('%Y-%m-%d %H:%M:%S'))
        if st in VARIANT_STAGES: info['hd'] = bool(getattr(self.a, 'hd', False))
        json.dump(info, open(os.path.join(self.work, 'stage_%s.done' % st), 'w'), indent=1)

    def run(self, cmd, cwd=None, env=None):
        self.log('>> ' + ' '.join(str(c) for c in cmd)); t = time.time()
        p = subprocess.run([str(c) for c in cmd], cwd=cwd or self.root, env=dict(os.environ, **(env or {})),
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode:
            raise BuildError('%s failed (%d):\n%s' % (cmd[1] if len(cmd) > 1 else cmd[0], p.returncode,
                                                       '\n'.join((p.stdout + p.stderr).splitlines()[-20:])))
        for ln in p.stdout.splitlines():
            if ln.lstrip().startswith('NOTE:'): self.log(ln.strip())
        self.log('   %.1f s: %s' % (time.time() - t, ' '.join(os.path.basename(str(c)) for c in cmd[1:4] if c != '-I')))
        return p.stdout

    def together(self, *chains):
        """Run these functions at the same time (none needs what another makes). An error stops the stage once the others are through."""
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(len(chains)) as ex:
            for f in [ex.submit(c) for c in chains]: f.result()

    # ---------------------------------------------------------------- A discs
    def check_release(self, k):
        """#185: the disc's serial and version first, so that another release gets a clear message."""
        import discid
        p = self.images.get(k, self.discs[k])
        if not os.path.exists(p): raise BuildError('missing disc folder or image: %s' % DISCS[k]['title'])
        d = discid.identify(p, k)
        if d.error: raise BuildError('%s\n%s' % (d.error, p))
        self.log('disc: %s %s (%s)' % (d.serial, 'version ' + d.version if d.version else '(version not given)', d.region))

    def check_disc(self, k, root, need_all=True):
        """The disc's files: present, size, and SHA-256 where DISCS has one (need_all=False: only those with one)."""
        if not root or not os.path.isdir(root): raise BuildError('missing disc folder or image: %s' % DISCS[k]['title'])
        d = release(k, folder_size(root))
        for rel, (size, want) in d['files'].items():
            if not need_all and not want: continue
            p = find(root, rel)
            if not p: raise BuildError('%s: %s not found in %s' % (d['title'], rel, self.images.get(k, root)))
            if size is not None and os.path.getsize(p) != size:
                raise BuildError('%s: %s is %d bytes, expected %d (wrong version or modified)' % (d['title'], rel, os.path.getsize(p), size))
            if want and sha256(p) != want:
                raise BuildError('%s: %s is not the original file (SHA-256 differs)' % (d['title'], rel))

    def another_disc(self):
        """the discs whose release is not the one the finished stages were made from (#185): then nothing of them counts"""
        import discimg
        try:
            with open(os.path.join(self.work, 'stage_discs.done')) as f: made = json.load(f)
        except (OSError, ValueError): return []
        out = []
        for k in DISCS:
            old = made.get(k); old = DISCS[k]['title'] if old in (None, 'ok') else old
            if k in self.images:
                try: im = discimg.Image(self.images[k])
                except (discimg.ImageError, OSError): continue                          # read_images() or the discs stage says what is wrong
                try: now = release(k, lambda r: im.size(r) if im.lookup(r) else None)['title']
                finally: im.close()
            elif os.path.isdir(self.discs[k]): now = release(k, folder_size(self.discs[k]))['title']
            else: continue
            if now != old: out.append('%s, not %s' % (now, old))
        return out

    def st_discs(self):
        res = {}
        for k, d in DISCS.items():
            if k not in self.images: self.check_release(k)      # an image: read_images did
            self.check_disc(k, self.discs[k]); t = release(k, folder_size(self.discs[k]))['title']; res[k] = t; self.log('OK  ' + t)
        return res

    def read_images(self):
        """#19: a disc given as an image. The files the build reads are copied out of it into <work>/discs/<slot>, with
        the image's own names: the whole PSP disc (the assemble stage copies it into the game folder), SLUS + GAME.DAT
        of a PS2 disc. The image itself is only read. Done once per image (<work>/discs/<slot>.json names it), before
        the first stage that runs, kept for a rerun of later stages and removed after a complete build. The PSP disc's
        small files are read and checked first, so a wrong disc stops before its 1 GB is copied; every image read
        again is checked as in the discs stage (a different image could follow a failed run)."""
        import discimg
        fresh = False
        for k, img in self.images.items():
            d = DISCS[k]; dest = self.discs[k]; mark = dest + '.json'
            st = os.stat(img); key = dict(image=img, size=st.st_size, mtime=int(st.st_mtime))
            try:
                with open(mark) as f: old = json.load(f)
            except (OSError, ValueError):
                old = None
            if os.path.isdir(dest) and old == key:
                self.log('disc image already read: %s' % img); continue
            self.check_release(k)
            if os.path.exists(mark): os.remove(mark)
            if os.path.isdir(dest): shutil.rmtree(dest, onerror=rm_readonly)
            try:
                im = discimg.Image(img)
                try:
                    if k != 'lsw2_psp': d = release(k, lambda r: im.size(r) if im.lookup(r) else None)
                    small = list(d['files'])
                    names = im.names() if k == 'lsw2_psp' else [im.lookup(r)[0] for r in small if im.lookup(r)]
                    need = sum(im.size(r) for r in names)
                finally:
                    im.close()
                os.makedirs(dest)
                free = shutil.disk_usage(dest).free
                if free < need + (256 << 20):
                    raise BuildError('%s: reading the disc image needs %.1f GB free in %s (%.1f GB free)'
                                     % (d['title'], need / 2 ** 30, self.work, free / 2 ** 30))
                self.log('reading %s from %s (%.0f MB)' % (d['title'], img, need / 2 ** 20))
                self.progress(0, 'Reading the disc image: %s' % d['title'])
                if k == 'lsw2_psp':                                     # the identity files first
                    discimg.extract(img, dest, [r for r in small if DISCS[k]['files'][r][1]], log=self.log)
                    self.check_disc(k, dest, need_all=False)
                n = discimg.extract(img, dest, None if k == 'lsw2_psp' else small, log=self.log)
            except discimg.ImageError as e:
                raise BuildError('%s: %s' % (d['title'], e))
            except OSError as e:
                raise BuildError('%s: the disc image %s cannot be read (%s)' % (d['title'], img, e))
            self.check_disc(k, dest)
            with open(mark, 'w') as f: json.dump(key, f)
            self.log('OK  %s: %d files read from the image' % (d['title'], n)); fresh = True
        return fresh

    # ---------------------------------------------------------------- B base
    def st_base(self):
        """The released LSW2 mod build (installer repo 1.0.0-rc.1): EBOOT/BOOT, PARAM.SFO, pspdat.dat. Built by the
        installer repo's build.py (dev) or from its shipped deltas (installer/data/main.js, tools/delta.py)."""
        inst = os.path.join(PROJ, 'LSW1-2-restored-psp')
        out = os.path.join(self.work, 'base'); os.makedirs(out, exist_ok=True)
        data = json.loads(open(os.path.join(inst, 'installer', 'data', 'main.js'), encoding='utf-8').read()
                          .split('.main = ', 1)[1].rsplit('})(', 1)[0].rstrip().rstrip(';').rstrip())
        sys.path.insert(0, os.path.join(inst, 'tools'))
        import delta, base64                                            # noqa: E401
        psp = self.discs['lsw2_psp']
        for o in data['outputs']:
            if 'sameAs' in o: continue
            src = open(find(psp, o['from']), 'rb').read()
            res = delta.apply(src, base64.b64decode(o['delta']))
            if hashlib.sha256(res).hexdigest() != o['sha256']: raise BuildError('base: %s check failed' % o['path'])
            open(os.path.join(out, os.path.basename(o['path'])), 'wb').write(res)
        # archive: the changed entries are rebuilt from deltas, then written with ttdat (same as build.py)
        arc = data['archives'][0]
        mods = os.path.join(self.work, 'base_mods')
        shutil.rmtree(mods, ignore_errors=True)
        d = TTDat(find(psp, arc['path']))
        for e in arc['entries']:
            src = d.read(e['name'])
            if hashlib.sha256(src).hexdigest() != e['src']['sha256']: raise BuildError('base: %s is not original' % e['name'])
            res = delta.apply(src, base64.b64decode(e['delta']))
            if hashlib.sha256(res).hexdigest() != e['sha256']: raise BuildError('base: %s check failed' % e['name'])
            p = os.path.join(mods, *e['name'].split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'wb').write(res)
        d.f.close()
        dst = os.path.join(out, 'pspdat.dat')
        if os.path.lexists(dst): os.remove(dst)              # a rerun: the converters' archive is the same file (link), never written into
        self.run([sys.executable, os.path.join(inst, 'tools', 'ttdat.py'), 'replace', find(psp, arc['path']), dst, mods], cwd=inst)
        h = sha256(dst)
        want = '5580dc64d870cef9fc73833283bd72e619f4f5b4b8d146631c6ba58d19fb016b'
        if h != want: raise BuildError('base: pspdat.dat %s, expected the released %s' % (h[:12], want[:12]))
        self.log('base archive = released build (%s)' % h[:12])
        return dict(pspdat=h, eboot=sha256(os.path.join(out, 'EBOOT.BIN')))

    # ---------------------------------------------------------------- C extract
    def st_extract(self):
        """What the converters read, laid out like the developer tree under <root>/LSW1-PSP/work and build/."""
        L1 = os.path.join(self.root, 'LSW1-PSP'); W = os.path.join(L1, 'work'); B = os.path.join(L1, 'build')
        os.makedirs(W, exist_ok=True); os.makedirs(B, exist_ok=True)
        base = os.path.join(self.work, 'base', 'pspdat.dat')
        link(base, os.path.join(W, 'lsw2_pspdat.dat'))
        n, n1, n2 = self.unpack((base, os.path.join(W, 'lsw2psp'), None), (find(self.discs['lsw1_ps2'], 'GAME.DAT'), os.path.join(W, 'lsw1'), None),
                                (find(self.discs['lsw2_ps2'], 'game.dat'), os.path.join(W, 'lsw2ps2'), ('chars/',)))
        d = TTDat(base)
        with open(os.path.join(W, 'lsw2psp_files.txt'), 'w', encoding='latin-1') as f:
            f.write('%d named of %d\n' % (len(d.files), len(d.entries)))
            for k in sorted(d.files):
                e = d.entries[d.files[k]]; f.write('%s %d %s\n' % (k, e[2], 'Z' if e[3] else ''))
        d.f.close()
        psp = self.discs['lsw2_psp']
        audio = {}
        for sub in ('_music', '_cutscenes'):
            dd = find(psp, 'PSP_GAME/USRDIR/audio/' + sub)
            audio[sub] = sorted(x.rsplit('.', 1)[0].lower() for x in os.listdir(dd)) if dd else []
        json.dump(audio, open(os.path.join(B, 'lsw2_disc_audio.json'), 'w'))
        prog = next(f for f in release('lsw1_ps2', folder_size(self.discs['lsw1_ps2']))['files'] if f != 'GAME.DAT')     # under one name, whichever release it is
        shutil.copyfile(find(self.discs['lsw1_ps2'], prog), os.path.join(W, 'lsw1_SLUS_210.83.elf'))
        boot = os.path.join(self.root, 'work', 'inject', 'in'); os.makedirs(boot, exist_ok=True)
        shutil.copyfile(find(psp, 'PSP_GAME/SYSDIR/BOOT.BIN'), os.path.join(boot, 'BOOT.BIN'))
        self.log('extracted: LSW2 PSP %d, LSW1 PS2 %d, LSW2 PS2 chars %d files' % (n, n1, n2))
        return dict(lsw2psp=n, lsw1=n1, lsw2ps2_chars=n2, audio={k: len(v) for k, v in audio.items()})

    def unpack(self, *archives):
        """[(archive, folder, None or the names' beginnings)] -> how many files of each. Spread over the CPU cores: most are
        packed, and an antivirus looks at every new file while it is written."""
        parts = []; count = []
        for path, out, only in archives:
            d = TTDat(path); d.f.close()
            names = sorted((x for x in d.files if not only or x.startswith(only)), key=lambda x: d.entries[d.files[x]][0]); count.append(len(names))
            for p in sorted({os.path.join(out, *x.split('/')[:-1]) for x in names}): os.makedirs(p, exist_ok=True)
            part = []; size = 0                                             # in the order they lie on the disc, about 8 MB a part
            for x in names:
                part.append(x); size += d.entries[d.files[x]][2]
                if size > 8 << 20: parts.append((path, 0, out, part)); part = []; size = 0
            if part: parts.append((path, 0, out, part))
        jobs = max(1, min(8, os.cpu_count() or 1))
        if jobs == 1:
            for x in parts: _unpack_part(x)
        else:
            import workers                                  # LSW1-PSP/tools
            for _ in workers.each(_unpack_part, parts, jobs): pass
        for f in _arc.values(): f.f.close()
        _arc.clear()
        return count


    # ---------------------------------------------------------------- code
    def st_code(self):
        """Our own code into the staging root (same layout as the project, so the tested scripts run unchanged)."""
        for rel in CODE:
            if os.path.isdir(os.path.join(PROJ, rel)): shutil.rmtree(os.path.join(self.root, rel), ignore_errors=True)
        return dict(files=copy_code(self.root))

    def tools_env(self):
        if sys.platform == 'darwin':              # built by tools/mac/build_tools.sh; vag2wav decodes the VAGs instead of FFmpeg
            ff, at = (os.path.join(PROJ, 'build_setup', 'mac', 'bin', n) for n in ('vag2wav', 'atracdenc'))
        else:
            ff = os.path.join(PROJ, 'tools', 'downloads', 'ffmpeg', 'ffmpeg-n9.1-latest-win64-gpl-9.1', 'bin', 'ffmpeg.exe')
            at = os.path.join(PROJ, 'tools', 'atracdenc_build', 'build', 'atracdenc.exe')
        ff = os.environ.get('FFMPEG') or ff; at = os.environ.get('ATRACDENC') or at
        for x, what in ((ff, 'FFmpeg'), (at, 'atracdenc')):
            if not os.path.isfile(x): raise BuildError('%s not found (%s)' % (what, x))
        return dict(FFMPEG=ff, ATRACDENC=at, PYTHONIOENCODING='utf-8')

    # ---------------------------------------------------------------- audio
    def st_audio(self):
        """LSW1's music, VAG -> ATRAC3plus .at3: every track LSW1 has that the LSW2 disc does not already ship
        (the Diner's inside/outside + ambience, and each LSW1 level's music). LSW2's own copies (ep1_1_*, credits2m,
        Maul/Dooku/Vader) stay as Sony encoded them."""
        L1 = os.path.join(self.root, 'LSW1-PSP')
        src = os.path.join(L1, 'work', 'lsw1', 'audio', '_music')
        have = sorted({x[:-6].lower() for x in os.listdir(src) if x.lower().endswith('_l.vag')})
        disc = set(json.load(open(os.path.join(L1, 'build', 'lsw2_disc_audio.json')))['_music'])
        todo = [m for m in have if m not in disc]
        missing = [m for m in DINER_MUSIC if m not in todo]
        if missing: raise BuildError('audio: LSW1 music source lacks %s' % missing)
        self.run([sys.executable, '-I', 'tools/cutaudio.py', '--music'] + todo, cwd=L1, env=self.tools_env())
        out = os.path.join(L1, 'build', 'musicaudio')
        got = sorted(x for x in os.listdir(out) if x.endswith('.at3'))
        if sorted(m + '.at3' for m in todo) != got: raise BuildError('audio: got %s' % got)
        return dict(music={g: sha256(os.path.join(out, g))[:12] for g in got})

    # ---------------------------------------------------------------- hd (optional)
    def st_hd(self):
        """--hd: PS2 HD textures (work/hd_tex, the tested variant): LSW2's UI, level and character textures upgraded
        from the player's PS2 disc, appended to the base archive, which the Diner and LSW1 stages then build on.
        Without --hd the plain base archive is used."""
        L1 = os.path.join(self.root, 'LSW1-PSP'); W = os.path.join(L1, 'work')
        base = os.path.join(self.work, 'base', 'pspdat.dat'); arc = os.path.join(W, 'lsw2_pspdat.dat')
        if not getattr(self.a, 'hd', False):
            link(base, arc)                                 # st_base has just checked its hash
            with open(os.path.join(self.work, 'stage_base.done')) as f: return dict(archive=json.load(f)['pspdat'][:12])
        ps2 = os.path.join(self.root, 'work', 'lsw2ps2')
        if os.path.lexists(arc): os.remove(arc)              # may be the base archive itself (link): never written into
        n, = self.unpack((find(self.discs['lsw2_ps2'], 'game.dat'), ps2, ('levels/', 'stuff/')))
        hd = os.path.join(self.work, 'hd'); shutil.rmtree(hd, ignore_errors=True); os.makedirs(hd)
        empty = os.path.join(hd, 'no_base_mods'); os.makedirs(empty)  # lsw2psp is extracted from the modded base already
        self.run([sys.executable, '-I', 'work/hd_tex/tools/build_hd.py', '--ps2', ps2, '--psp', os.path.join(W, 'lsw2psp'),
                  '--out', hd, '--base-mods', empty, '--psp-chars', os.path.join(W, 'lsw2psp'), '--ps2-chars', ps2])
        inst = os.path.join(PROJ, 'LSW1-2-restored-psp')
        tt = os.path.join(inst, 'tools', 'ttdat.py')
        self.run([sys.executable, '-I', tt, 'replace', base, arc, os.path.join(hd, 'hd_mods')], cwd=inst)
        self.run([sys.executable, '-I', tt, 'verify', arc, os.path.join(hd, 'hd_mods')], cwd=inst)
        ratio = float(open(os.path.join(hd, 'pool_ratio.txt')).read().strip())
        return dict(ps2_files=n, archive=sha256(arc)[:12], pool_ratio=ratio)

    def hd_scene(self, psc_path, ps2_rel):
        """--hd: the same texture upgrade for a scene a later stage rebuilt (the Cantina map with the bridge)."""
        if not getattr(self.a, 'hd', False): return
        sys.path.insert(0, os.path.join(self.root, 'work', 'hd_tex', 'tools'))
        import hd_tex
        g = os.path.join(self.root, 'work', 'lsw2ps2', *ps2_rel.split('/'))
        new, nt, grow = hd_tex.build(open(psc_path, 'rb').read(), open(g, 'rb').read(), 256, log=lambda *x: None)
        if nt: open(psc_path, 'wb').write(new)
        self.log('hd: %s %d textures upgraded, +%d bytes' % (os.path.basename(psc_path), nt, grow))

    # ---------------------------------------------------------------- diner
    def st_diner(self):
        """Dexter's Diner + bridge/walkway + free-roam Mos Eisley, as the dev chain (work/diner/README.md run order,
        PROJECT_NOTES.md walkway): Dexter/WA-7 chars, FR data, bridge deck/door, walkway mesh (verified), Diner
        install, then the archive = base + chars + FR + hub map + Diner files."""
        R = self.root; L1 = os.path.join(R, 'LSW1-PSP'); py = sys.executable
        X = 'LSW1-PSP/work/lsw2psp'; D = 'work/diner/build'
        for d in ('diner', 'fr3', 'night', 'hubai', 'bridge5', 'walkway'): shutil.rmtree(os.path.join(R, D, d), ignore_errors=True)
        os.makedirs(os.path.join(R, D), exist_ok=True)
        os.makedirs(os.path.join(R, D, 'diner', 'psc'), exist_ok=True)               # diner_install writes the scene there
        # free-roam Mos Eisley at night (fr_mode.c points areas A-D at these copies): A and B from the level itself,
        # C and D from make_fr_data.py's copies; the crowd's scripts come from the hub's ai folder
        night = ['@' + D + '/night/pairs_night_moseisley_%s.txt' % a for a in 'abcd']
        def night_area(a, src):
            self.run([py, '-I', 'work/diner/tools/make_night_area.py', '%s/moseisley_%s' % (src, a), D + '/night',
                      '--hub', X + '/levels/map/map/ai'])

        def chars():
            self.run([py, '-I', '../work/diner/tools/diner_chars.py', '../work/diner/build/diner'], cwd=L1, env=self.tools_env())
            self.run([py, '-I', 'work/diner/tools/make_fr_data.py', X, D + '/fr3', '--chars=' + D + '/diner/chars.json'])
            for a in 'cd': night_area(a, D + '/fr3/levels/episode_iv/moseisley_fr')

        def bridge():
            for a in 'ab': night_area(a, X + '/levels/episode_iv/moseisley')
            # the bridge to the free-roam spaceport: a 4.45 x 1.4 collision deck from under the island edge (no gap at the
            # corners), walls along it and across its far end, the door halfway along the visible walkway (x 69.75), and
            # collision walls for the fences on both sides of its entrance
            self.run([py, '-I', 'work/diner/tools/add_bridge.py', X + '/levels/map/map/map.psc', X + '/levels/map/map/map.ter',
                      X + '/levels/map/map/map.txt', D + '/bridge5', '--x', '67.3', '--len', '4.45', '--width', '1.4',
                      '--fence', '1.0', '--door-at', '2.45', '--walls',
                      '67.42,-0.90,67.15,-0.36,1.0,60,-1.65;67.15,-0.36,66.85,0.18,1.0,60,-1.65;'
                      '67.62,-2.42,67.32,-2.95,1.0,60,-1.65;67.32,-2.95,67.20,-3.55,1.0,60,-1.65'])
            os.makedirs(os.path.join(R, D, 'walkway'), exist_ok=True)
            self.run([py, '-I', 'work/diner/tools/add_walkway_inst.py', D + '/bridge5/map.psc',      # visible: x 67.75..71.75
                      X + '/levels/episode_vi/endorbattle/endorbattle_a/endorbattle_a.psc', D + '/walkway/map_walk.psc',
                      '--ter', D + '/bridge5/map.ter', '--x', '67.75', '--z', '-1.65', '--length', '4.0', '--width', '1.4'])
            v = self.run([py, '-I', 'work/diner/tools/verify_walkway_inst.py', D + '/bridge5/map.psc', D + '/walkway/map_walk.psc'])
            if 'ALL CHECKS PASSED' not in v: raise BuildError('walkway verify:\n' + v[-800:])
            self.run([py, '-I', 'work/diner/tools/add_props_inst.py', D + '/walkway/map_walk.psc',   # Tatooine A's fence5, 2 a side
                      X + '/levels/episode_iv/tatooine/tatooine_a/tatooine_a.psc', 'fence5', D + '/walkway/map.psc',
                      '--at', '67.285,-0.630,116.6;67.000,-0.090,119.1;67.470,-2.685,-119.5;67.260,-3.250,-101.3',
                      '--ter', D + '/bridge5/map.ter'])
            self.hd_scene(os.path.join(R, D, 'walkway', 'map.psc'), 'levels/map/map/map.gsc')

        def install():
            self.run([py, '-I', '../work/diner/tools/diner_install.py', '../work/diner/build/diner'], cwd=L1, env=self.tools_env())

        self.together(install, chars, bridge)
        # hub scripts: the parked landspeeder's idle script (lsw1_crowd.c) and its line in the hub's script list
        hubai = os.path.join(R, D, 'hubai'); os.makedirs(hubai, exist_ok=True)
        st = open(os.path.join(R, X, 'levels', 'map', 'map', 'ai', 'script.txt'), 'rb').read()
        if b'hubpark' not in st: st = st.rstrip(b'\r\n') + b'\r\nhubpark'
        open(os.path.join(hubai, 'script.txt'), 'wb').write(st)
        park = open(os.path.join(R, 'work', 'hubmod', 'levels', 'map', 'map', 'ai', 'hubpark.scp'), 'rb').read()
        open(os.path.join(hubai, 'hubpark.scp'), 'wb').write(park.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))   # CRLF, as the game's scripts
        with open(os.path.join(hubai, 'pairs_hubai.txt'), 'w') as f:
            for n in ('script.txt', 'hubpark.scp'): f.write('levels/map/map/ai/%s=%s\n' % (n, os.path.join(hubai, n)))
        hub = os.path.join(R, D, 'walkway', 'pairs_hub.txt')
        with open(hub, 'w') as f:
            for name, path in (('map.psc', D + '/walkway/map.psc'), ('map.ter', D + '/bridge5/map.ter'), ('map.txt', D + '/bridge5/map.txt')):
                f.write('levels\\map\\map\\%s=%s\n' % (name, os.path.join(R, path)))
        arc = os.path.join(R, D, 'pspdat_diner.dat')
        if os.path.exists(arc): os.remove(arc)
        self.run([py, '-I', 'work/diner/tools/add_files.py', 'LSW1-PSP/work/lsw2_pspdat.dat', arc,
                  '@' + D + '/diner/pairs_chars.txt', '@' + D + '/fr3/pairs_fr.txt'] + night +
                 ['@' + D + '/hubai/pairs_hubai.txt', '@' + hub, '@' + D + '/diner/pairs_diner.txt'])
        return dict(archive=sha256(arc)[:12], size=os.path.getsize(arc))


    # ---------------------------------------------------------------- lsw1
    def st_lsw1(self):
        """LSW1 levels: work/lsw1_levels/tools/pc_run_all.py steps manifest -> verify on top of the fresh Diner archive
        (its tested pipeline, unchanged). --dev also compiles the EBOOT with zig (junction to the project's zig)."""
        R = self.root; eb = os.path.join(R, 'work', 'inject', 'out_lsw1', 'EBOOT.BIN'); code = eboot_code(R)      # of what is compiled below
        if os.path.exists(eb + '.code'): os.remove(eb + '.code')
        zig = 'zig-aarch64-macos-0.17.1' if sys.platform == 'darwin' else 'zig-x86_64-windows-0.17.1'
        zig_src = os.path.join(PROJ, 'tools', zig); zig_dst = os.path.join(R, 'tools', zig)
        if self.a.dev and not os.path.exists(zig_dst):
            os.makedirs(os.path.dirname(zig_dst), exist_ok=True)
            if os.name == 'nt': subprocess.run(['cmd', '/c', 'mklink', '/J', zig_dst, zig_src], check=True, capture_output=True)
            else: os.symlink(zig_src, zig_dst)
        fsp_h = os.path.join(R, 'work', 'lsw1_levels', 'src', 'lsw1_vehicle_fsp.h')
        if self.a.dev and not os.path.isfile(fsp_h):   # made from the player's own disc: it is not in the repository
            self.run([sys.executable, '-I', os.path.join(R, 'work', 'lsw1_areacode', 'gen_vehicle_fsp.py'),
                      os.path.join(R, 'LSW1-PSP', 'work', 'lsw1', 'levels', 'episode_iii', 'chapter_01', 'dogfight_a',
                                   'dogfight_a.fsp'), fsp_h])
        steps = ['manifest', 'chars', 'install', 'addfiles'] + (['build', 'verify'] if self.a.dev else [])
        arc = 'work/diner/build/pspdat_diner.dat'
        for st in steps:
            self.run([sys.executable, '-I', 'work/lsw1_levels/tools/pc_run_all.py', '--only', st, '--diner-archive', arc],
                     env=self.tools_env())
        out = {}
        if os.path.isfile(eb): out['eboot'] = sha256(eb)[:12]
        if self.a.dev and not switches():                             # for make_release_data.py
            with open(eb + '.code', 'w') as f: f.write(code)
        return out


    # ---------------------------------------------------------------- assemble
    def final_eboot(self):
        """--dev: the EBOOT the pipeline just compiled. Otherwise: the shipped delta against the disc's BOOT.BIN
        (release_data/eboot_full.json: tools/make_release_data.py; holds only our code and patched words)."""
        if self.a.dev:
            eb = os.path.join(self.root, 'work', 'inject', 'out_lsw1', 'EBOOT.BIN')
            if not os.path.isfile(eb): raise BuildError('dev EBOOT missing (stage lsw1 with --dev)')
            return open(eb, 'rb').read()
        sys.path.insert(0, os.path.join(PROJ, 'LSW1-2-restored-psp', 'tools'))
        import delta, base64                                            # noqa: E401
        rd = json.load(open(os.path.join(PROJ, 'tools', 'release_data', 'eboot_full.json')))
        check_release_data(rd)
        src = open(find(self.discs['lsw2_psp'], 'PSP_GAME/SYSDIR/BOOT.BIN'), 'rb').read()
        if hashlib.sha256(src).hexdigest() != rd['src_sha256']: raise BuildError('BOOT.BIN is not the original')
        res = delta.apply(src, base64.b64decode(rd['delta']))
        if hashlib.sha256(res).hexdigest() != rd['sha256']: raise BuildError('EBOOT delta check failed')
        return res

    def hd_eboot(self, eb):
        """--hd: the HD variant's two data changes (work/hd_tex/tools patch_pool.py / patch_lobby.py): a larger fixed
        character pool (ratio from build_hd.py) and its own co-op lobby names."""
        import pspelf
        d = bytearray(eb); va, stock, lsw1 = 0x25bf74, 0x559999, 0x859999    # lsw1: the LSW1 port's level pool (+3 MB,
        off = next(p['off'] + va - p['vaddr'] for p in pspelf.parse(d)['ph'] if p['type'] == 1 and p['vaddr'] <= va < p['vaddr'] + p['filesz'])
        cur = struct.unpack_from('<I', d, off)[0]                        # work/lsw1_levels/tools/post_pool.py: the podrace needs it)
        if cur not in (stock, lsw1): raise BuildError('hd: pool word is 0x%x, neither stock nor the LSW1 port\'s' % cur)
        ratio = float(open(os.path.join(self.work, 'hd', 'pool_ratio.txt')).read().strip())
        struct.pack_into('<I', d, off, (cur + int(stock * (ratio - 1.0)) + 15) & ~15)   # the HD characters' growth on top
        # stock name, then net_delay.c's template: STARWNT0 (input-stream builds) or STARWDL2 (fixed-delay builds, e.g.
        # an EBOOT made from release data that predates the input stream); exactly one of the two must be there
        tpl = [(o, n) for o, n in ((b'STARWNT0\x00', b'STARHNT0\x00'), (b'STARWDL2\x00', b'STARHDL2\x00')) if d.count(o)]
        if len(tpl) != 1: raise BuildError('hd: lobby template: %s' % ([o for o, _ in tpl] or 'none found'))
        for old, new in [(b'STARWARS\x00', b'STARWHD0\x00')] + tpl:
            if d.count(old) != 1: raise BuildError('hd: lobby string %r found %d times' % (old, d.count(old)))
            i = d.index(old); d[i:i + len(new)] = new
        return bytes(d)

    def disc_eboot(self, eb):
        """#185: the levels differ a little between LSW1's releases (their collision too), and in co-op both consoles work the game out for
        themselves: a lobby of its own for each release. The fifth letter of net_delay.c's template, W or (HD) H."""
        n = os.path.getsize(os.path.join(self.root, 'LSW1-PSP', 'work', 'lsw1_SLUS_210.83.elf'))      # the disc the levels were made from
        lobby = next(d for d in [DISCS['lsw1_ps2']] + DISCS['lsw1_ps2']['also'] if n == next(iter(d['files'].values()))[0]).get('lobby')
        if not lobby: return eb
        d = bytearray(eb); at = [(d.find(b'STAR%cNT0\x00' % c), n) for c, n in zip(b'WH', lobby) if d.count(b'STAR%cNT0\x00' % c)]
        if len(at) != 1 or d.count(d[at[0][0]:at[0][0] + 9]) != 1: raise BuildError('lobby template: %d found, expected one' % len(at))
        d[at[0][0] + 4] = at[0][1]; return bytes(d)

    def st_assemble(self):
        """The output game folder: the disc's files + EBOOT/BOOT, PARAM.SFO (base: MEMSIZE=1, TITLE = XMB_TITLE),
        pspdat.dat, the loose music/cutscene .at3 streams and LSW1's intro movie. XMB (#139, LSW1-PSP/tools/xmb_art.py, from the player's two discs):
        ICON0.PNG with the LSW1+2 logo, and PIC1.PNG split on a diagonal between a frame of LSW1's intro movie and the
        disc's own (with no FFmpeg to read the movie the disc's PIC1.PNG stays); no PIC0, as on the disc; SND0.AT3 stays. The
        firmware UPDATE folder is left as on the disc (like the released installer)."""
        out = os.path.abspath(self.a.out); psp = self.discs['lsw2_psp']
        check_out(out)
        if os.path.exists(out): shutil.rmtree(out, onerror=rm_readonly)   # files copied from the disc keep its read-only flag on Windows
        skip = {'psp_game/sysdir/eboot.bin', 'psp_game/sysdir/boot.bin', 'psp_game/param.sfo', 'psp_game/usrdir/pspdat.dat'}
        import mkiso
        def ign(d, names):
            rd = os.path.relpath(d, psp).replace(os.sep, '/').lower()
            return [n for n in names if ('%s/%s' % (rd, n.lower())).lstrip('./') in skip or mkiso.junk(n)]
        os.makedirs(out)                                  # the marker first: a copy that was cut short is still known as ours
        with open(os.path.join(out, '.lsw_full_build'), 'w') as f: f.write('created by tools/full_build.py %s\n' % time.ctime())
        shutil.copytree(psp, out, ignore=ign, dirs_exist_ok=True)
        eb = self.final_eboot()
        if getattr(self.a, 'hd', False): eb = self.hd_eboot(eb)
        eb = self.disc_eboot(eb)
        import prxlayout                                  # the layout a real PSP can load, checked against its loader (#12)
        try: eb = prxlayout.final(eb)
        except ValueError as e: raise BuildError('EBOOT.BIN: %s' % e)
        sysdir = os.path.dirname(find(psp, 'PSP_GAME/SYSDIR/BOOT.BIN')).replace(psp, out)
        for n in ('EBOOT.BIN', 'BOOT.BIN'): open(os.path.join(sysdir, n), 'wb').write(eb)
        import sfo, xmb_art
        open(os.path.join(out, 'PSP_GAME', 'PARAM.SFO'), 'wb').write(
            sfo.set_str(open(os.path.join(self.work, 'base', 'PARAM.SFO'), 'rb').read(), 'TITLE', XMB_TITLE))
        L1 = os.path.join(self.root, 'LSW1-PSP', 'work')
        from PIL import Image
        p1 = find(psp, 'PSP_GAME/PIC1.PNG')
        frame = xmb_art.lsw1_frame(xmb_art.lsw1_movie(os.path.join(L1, 'lsw1')))
        if frame is None: print('  XMB: no FFmpeg to read LSW1\'s intro movie: the LSW2 disc\'s PIC1.PNG stays')
        xmb = xmb_art.lsw12(open(os.path.join(L1, 'lsw2psp', 'levels', 'titles', 'titles.psc'), 'rb').read(),
                            open(os.path.join(L1, 'lsw1', 'levels', 'titles', 'titles.gsc'), 'rb').read(),
                            Image.open(p1) if p1 else None, frame)
        for n in ('ICON0.PNG', 'PIC1.PNG'):
            if n not in xmb: continue
            d = find(out, 'PSP_GAME/' + n) or os.path.join(out, 'PSP_GAME', n)
            if os.path.exists(d): os.chmod(d, os.stat(d).st_mode | stat.S_IWRITE)   # copied read-only from the disc on Windows
            open(d, 'wb').write(xmb[n])
        usr = os.path.join(out, 'PSP_GAME', 'USRDIR')
        import pmf                                        # LSW1's intro movie for the title screen and the Trailers list (#218)
        mv = os.path.join(usr, 'movies', 'ntsc'); intro = xmb_art.lsw1_movie(os.path.join(L1, 'lsw1'))
        b = pmf.pmf(intro, atracdenc=self.tools_env()['ATRACDENC'])
        if b is None:                                     # the program plays this file: it must be there
            print('  NOTE: no FFmpeg or no C library to convert LSW1\'s intro movie: LSW2\'s is shown in its place')
            shutil.copyfile(find(out, 'PSP_GAME/USRDIR/movies/ntsc/demointro.pmf'), os.path.join(mv, 'lsw1intro.pmf'))
        else:
            with open(os.path.join(mv, 'lsw1intro.pmf'), 'wb') as f: f.write(b)
        pspdat = copy_sha256(os.path.join(self.root, 'work', 'lsw1_levels', 'build', 'pspdat.dat'), os.path.join(usr, 'pspdat.dat'))
        n = 0; seen = {}
        for lst, rel_base in ((os.path.join(self.root, 'work', 'diner', 'build', 'diner', 'audio_files.txt'), self.root),
                              (os.path.join(self.root, 'work', 'lsw1_levels', 'build', 'lsw1', 'audio_files.txt'), os.path.join(self.root, 'LSW1-PSP'))):
            for ln in open(lst, encoding='utf-8'):
                if '=' not in ln: continue
                k, v = ln.strip().split('=', 1)
                v = v if os.path.isabs(v) else os.path.join(rel_base, v)
                seen[k.replace(os.sep, '/').replace(chr(92), '/')] = v                        # later list wins (same as pc_run_all)
        for k, v in sorted(seen.items()):
            if not os.path.isfile(v): raise BuildError('audio source missing: %s (%s)' % (v, k))
            if not mkiso.psp_name(k): raise BuildError('a PSP cannot open a file with this name: %s' % k)
            d = os.path.join(usr, *k.split('/')); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(v, d); n += 1
        return dict(eboot=hashlib.sha256(eb).hexdigest()[:12], pspdat=pspdat[:12], audio=n)

    def st_iso(self):
        """Optional (--iso): the output folder as an ISO 9660 image next to it (<out>.iso) for a PSP with custom
        firmware (copy to ms0:/ISO). Written by tools/mkiso.py and read back file by file."""
        if not getattr(self.a, 'iso', False): return dict(skipped=True)
        import mkiso
        out = os.path.normpath(os.path.abspath(self.a.out)); iso = out + '.iso'
        size, n = mkiso.make(out, iso)
        cnt, bad = mkiso.verify(iso, out)
        if bad: raise BuildError('the ISO does not match the game folder: %s' % ', '.join(bad[:10]))
        self.log('ISO: %s (%d files, %.0f MB, verified)' % (iso, cnt, size / 1048576))
        return dict(iso=iso, files=cnt, size=size)

    # ---------------------------------------------------------------- driver
    def go(self):
        for k, d in self.discs.items():                   # the assemble stage copies the PSP disc: never into itself
            for p in (self.work, os.path.abspath(self.a.out)):
                if k not in self.images and inside(p, d): raise BuildError('%s is inside the disc folder %s. Choose another place.' % (p, d))
        os.makedirs(self.root, exist_ok=True)
        fastlib(self.log)
        # The converters read about 90 experiment switches from the environment (GEN_*, MS_*, CHAR_*, HUB_*, LSW1_*,
        # ...); a leftover shell variable would silently change the game. Every one that is set goes into the log.
        exp = switches()
        if exp: self.log('NOTE: build switches set in the environment: %s' % ', '.join('%s=%s' % (k, os.environ[k]) for k in exp))
        start = STAGES.index(self.a.stage) if self.a.stage else 0
        stop = STAGES.index(self.a.until) if self.a.until else len(STAGES) - 1
        if stop >= STAGES.index('assemble') and not self.a.dev: check_release_data()   # now, not after the long stages
        if stop >= STAGES.index('assemble'): check_out(os.path.abspath(self.a.out))   # #186: now, not after the long stages
        redo = False; other = self.another_disc()
        if other: self.log('NOTE: another disc than the finished stages were made from (%s): all of them are done again' % '; '.join(other))
        for i, st in enumerate(STAGES[:stop + 1]):
            if not redo and not other and self.done(st) and (self.a.stage is None or i < start): continue   # finished: skip unless restarted
            if not redo and self.images: self.read_images()                 # #19: only when a stage will run
            if not redo:                                                   # what is out of date from here on must not count after a stop
                for x in STAGES[i:]:
                    p = os.path.join(self.work, 'stage_%s.done' % x)
                    if os.path.exists(p): os.remove(p)
            redo = True                                                    # a redone stage invalidates the later ones
            if True:
                t = time.time(); self.log('== stage %s' % st); self.progress(i / len(STAGES), 'Step %d of %d: %s' % (i + 1, len(STAGES), st))
                info = getattr(self, 'st_' + st)()
                self.mark(st, dict(info or {}, seconds=round(time.time() - t, 1)))
                self.log('== stage %s done in %.0f s' % (st, time.time() - t))
        if self.images and stop == len(STAGES) - 1:                        # complete: the files read from the images go
            for k in self.images:                                           # (a later run reads the image again)
                if os.path.isdir(self.discs[k]): shutil.rmtree(self.discs[k], onerror=rm_readonly)
                if os.path.exists(self.discs[k] + '.json'): os.remove(self.discs[k] + '.json')


def main(argv=None):
    if sys.version_info < (3, 12): sys.exit('Python %d.%d is too old: 3.12 or newer is needed (SETUP.md)' % sys.version_info[:2])
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--lsw2-psp', required=True); ap.add_argument('--lsw2-ps2', required=True)
    ap.add_argument('--lsw1-ps2', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--work'); ap.add_argument('--stage', choices=STAGES); ap.add_argument('--until', choices=STAGES)
    ap.add_argument('--dev', action='store_true'); ap.add_argument('--reference')
    ap.add_argument('--hd', action='store_true', help='PS2 HD textures variant (PSP-2000/3000/Go)')
    ap.add_argument('--iso', action='store_true', help='also write <out>.iso (for a PSP with custom firmware)')
    a = ap.parse_args(argv)
    try:
        Build(a).go()
    except BuildError as e:
        print('BUILD FAILED: %s' % e, flush=True); return 1
    except Exception as e:                         # a lost worker, no space: left to PyInstaller, Setup.exe --cli would show a box and wait for a click
        import traceback
        traceback.print_exc(); print('BUILD FAILED: %s' % (str(e) or type(e).__name__), flush=True); return 1
    print('BUILD OK', flush=True); return 0


if __name__ == '__main__':
    sys.exit(main())
