"""LSW1-PSP setup: builds LSW1_PSP.iso on the player's PC from their own discs (no game data is distributed).

    lsw1_setup.py --psp <LSW2 PSP iso> --ps2 <LSW1 PS2 iso> [--lsw2-ps2 <LSW2 PS2 iso>] [--out LSW1_PSP.iso]
                  [--work DIR] [--keep] [--no-verify]

Steps: check the discs (size + MD5) -> extract what the build reads into a scratch folder (work/, build/textest/)
-> run the normal build (tools/build_lsw1.py, cutaudio, xmb_art, build_iso) there -> LSW1_PSP.iso -> delete the
scratch folder. All conversion happens here, on the PC; the ISO the PSP runs does no conversion.

The LSW2 PS2 disc is optional: three LSW1 characters (bob, padmeuptheduff, mawhonic) borrow skeletons from its
character files; without it they are converted on their own skeletons instead.

Needs FFmpeg (VAG audio decode) and atracdenc (ATRAC3plus encode, patched build shipped with Setup)."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from iso9660 import ISO           # noqa: E402
from ttdat import TTDat           # noqa: E402

VERSION = '0.1.0'

DISCS = {
    'psp': dict(title='LEGO Star Wars II: The Original Trilogy (PSP, USA, ULUS-10155)', size=1225359360,
                md5='16e1d0b9aef892b5794996b36d2a7b1b', probe='PSP_GAME/USRDIR/pspdat.dat'),
    'ps2': dict(title='LEGO Star Wars: The Video Game (PS2, USA, SLUS-21083)', size=1869316096,
                md5='48cf20e6476d6f4f20992522a2d2d37e', probe='SLUS_210.83'),
    'lsw2ps2': dict(title='LEGO Star Wars II: The Original Trilogy (PS2, USA, SLUS-21409)', size=4610850816,
                    md5='c89beea1f18daa080602253118dd8b34', probe='SLUS_214.09'),
}
# MD5 of the ISO this version of the tools produces (all three discs given). Empty = not recorded.
EXPECTED_OUT = {'full': '', 'two_discs': ''}
FREE_SPACE = 9 << 30


def frozen(): return getattr(sys, 'frozen', False)


def resource(*p):
    """Bundled file: next to the tools in a source checkout, in the unpacked bundle when frozen."""
    base = getattr(sys, '_MEIPASS', os.path.dirname(HERE))
    return os.path.join(base, *p)


class Setup:
    def __init__(self, psp, ps2, lsw2ps2=None, out='LSW1_PSP.iso', work=None, keep=False, verify=True,
                 log=None, progress=None):
        self.src = dict(psp=psp, ps2=ps2, lsw2ps2=lsw2ps2 or None)
        self.out = os.path.abspath(out)
        self.work = os.path.abspath(work or os.path.join(os.path.dirname(self.out), 'lsw1_setup_tmp'))
        self.keep, self.verify = keep, verify
        self.log = log or (lambda m, quiet=False: quiet or print(m, flush=True))
        self.progress = progress or (lambda frac, text='': None)
        self.ffmpeg = self.atracdenc = None

    # ---------------------------------------------------------------- checks
    def find_tools(self):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable if frozen() else __file__))
        cands = [os.environ.get('FFMPEG'), os.path.join(exe_dir, 'ffmpeg.exe'), os.path.join(exe_dir, 'tools', 'ffmpeg.exe'),
                 shutil.which('ffmpeg'),
                 os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Links', 'ffmpeg.exe')]
        self.ffmpeg = next((c for c in cands if c and os.path.isfile(c)), None)
        if not self.ffmpeg:
            raise SetupError('FFmpeg was not found. Install it (Setup can do this with Windows Package Manager), '
                             'or put ffmpeg.exe next to Setup.exe.')
        cands = [os.environ.get('ATRACDENC'), resource('bin', 'atracdenc.exe'),
                 os.path.join(os.path.dirname(HERE), 'ext', 'atracdenc', 'build', 'src', 'atracdenc.exe')]
        self.atracdenc = next((c for c in cands if c and os.path.isfile(c)), None)
        if not self.atracdenc:
            raise SetupError('atracdenc.exe is missing from the Setup package.')
        self.log('FFmpeg: %s' % self.ffmpeg)

    def check_discs(self):
        for k in ('psp', 'ps2', 'lsw2ps2'):
            p = self.src[k]; d = DISCS[k]
            if p is None:
                if k != 'lsw2ps2': raise SetupError('Missing disc: %s' % d['title'])
                self.log('LSW2 PS2 disc not given: 3 characters use their own skeletons.')
                continue
            if not os.path.isfile(p): raise SetupError('Not found: %s' % p)
            try:
                with ISO(p) as iso: iso.entry(d['probe'])
            except (ValueError, FileNotFoundError):
                raise SetupError('%s is not %s.' % (os.path.basename(p), d['title']))
            sz = os.path.getsize(p)
            if sz != d['size']:
                raise SetupError('%s: %d bytes, expected %d for %s (wrong region/version or a modified image).'
                                 % (os.path.basename(p), sz, d['size'], d['title']))
            if self.verify:
                h = hashlib.md5(); done = 0
                with open(p, 'rb') as f:
                    while True:
                        b = f.read(1 << 23)
                        if not b: break
                        h.update(b); done += len(b)
                        self.progress(done / sz, 'Checking %s' % os.path.basename(p))
                if h.hexdigest() != d['md5']:
                    raise SetupError('%s: MD5 %s does not match %s (expected %s).'
                                     % (os.path.basename(p), h.hexdigest(), d['title'], d['md5']))
            self.log('OK  %s' % d['title'])

    def check_space(self):
        os.makedirs(self.work, exist_ok=True)
        free = shutil.disk_usage(self.work).free
        if free < FREE_SPACE:
            raise SetupError('Not enough free space on %s: %.1f GB free, about %.0f GB needed while building.'
                             % (os.path.splitdrive(self.work)[0] or self.work, free / 2 ** 30, FREE_SPACE / 2 ** 30))

    # ---------------------------------------------------------------- extraction
    def extract(self):
        W = self.work
        work, textest = os.path.join(W, 'work'), os.path.join(W, 'build', 'textest')
        for d in (work, textest): shutil.rmtree(d, ignore_errors=True)
        os.makedirs(work); os.makedirs(os.path.join(W, 'build'), exist_ok=True)

        self.progress(0, 'Extracting the PSP disc')
        with ISO(self.src['psp']) as iso:
            iso.extract_tree(textest, skip={'psp_game/usrdir/pspdat.dat'})
            iso.extract('PSP_GAME/USRDIR/pspdat.dat', os.path.join(work, 'lsw2_pspdat.dat'),
                        lambda a, b: self.progress(a / b, 'Copying LSW2 data'))
            iso.extract('PSP_GAME/SYSDIR/BOOT.BIN', os.path.join(work, 'lsw2_psp_boot.bin'))
            audio = {}
            for d in ('_music', '_cutscenes'):
                pre = 'psp_game/usrdir/audio/%s/' % d
                audio[d] = sorted(p.rsplit('/', 1)[1].rsplit('.', 1)[0].lower()
                                  for p, _, _, isdir in iso.walk() if not isdir and p.lower().startswith(pre))
            json.dump(audio, open(os.path.join(W, 'build', 'lsw2_disc_audio.json'), 'w'))
        dat = os.path.join(work, 'lsw2_pspdat.dat')
        self.unpack(dat, 0, os.path.join(work, 'lsw2psp'), 'LSW2 PSP files')
        d = TTDat(dat)
        with open(os.path.join(work, 'lsw2psp_files.txt'), 'w', encoding='latin-1') as f:
            f.write('%d named of %d\n' % (len(d.files), len(d.entries)))
            for k in sorted(d.files):
                e = d.entries[d.files[k]]; f.write('%s %d %s\n' % (k, e[2], 'Z' if e[3] else ''))
        d.f.close()

        with ISO(self.src['ps2']) as iso:
            iso.extract('SLUS_210.83', os.path.join(work, 'lsw1_SLUS_210.83.elf'))
            _, ext, _, _ = iso.entry('GAME.DAT')
        self.unpack(self.src['ps2'], ext * 2048, os.path.join(work, 'lsw1'), 'LSW1 PS2 files')

        if self.src['lsw2ps2']:
            with ISO(self.src['lsw2ps2']) as iso:
                _, ext, _, _ = iso.entry('GAME.DAT')
            self.unpack(self.src['lsw2ps2'], ext * 2048, os.path.join(work, 'lsw2ps2'), 'LSW2 PS2 characters',
                        only=('chars/',))

        prx = resource('prx', 'lsw1.prx')
        os.makedirs(os.path.join(W, 'prx'), exist_ok=True)
        shutil.copyfile(prx, os.path.join(W, 'prx', 'lsw1.prx'))

    def unpack(self, path, base, out, what, only=None):
        d = TTDat(path, base)
        names = sorted(n for n in d.files if not only or n.startswith(only))
        d.f.close()
        jobs = [(path, base, out, names[i::64]) for i in range(64)]
        done = 0
        with Pool(min(8, os.cpu_count() or 2)) as pool:
            for n in pool.imap_unordered(_unpack_part, jobs):
                done += n; self.progress(done / max(1, len(names)), 'Unpacking %s' % what)
        self.log('Unpacked %d %s' % (len(names), what))

    # ---------------------------------------------------------------- build
    def tool(self, script, *args):
        # frozen: Setup.exe runs bundled tool modules itself (setup_main dispatches '<name>.py' arguments)
        cmd = ([sys.executable, script] if frozen() else [sys.executable, '-I', os.path.join(HERE, script)]) + list(args)
        env = dict(os.environ, FFMPEG=self.ffmpeg, ATRACDENC=self.atracdenc, PYTHONIOENCODING='utf-8',
                   LSW1_XMB_ASSETS=resource('assets', 'xmb'))
        self.log('>> %s %s' % (script, ' '.join(args)))
        p = subprocess.Popen(cmd, cwd=self.work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding='utf-8', errors='replace',
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        tail = []
        for line in p.stdout:
            line = line.rstrip(); tail = (tail + [line])[-40:]
            self.log('   ' + line, quiet=True)
        if p.wait():
            raise SetupError('%s failed (exit %d):\n%s' % (script, p.returncode, '\n'.join(tail[-15:])))

    def build(self):
        steps = [('Converting music', 'cutaudio.py', '--music'),
                 ('Converting cutscene audio', 'cutaudio.py'),
                 ('Making XMB artwork', 'xmb_art.py'),
                 ('Converting characters and levels', 'build_lsw1.py', 'build/textest/PSP_GAME/USRDIR/pspdat.dat'),
                 ('Writing the ISO', 'build_iso.py', 'build/textest', os.path.abspath(self.src['psp']), self.out)]
        for i, (text, *cmd) in enumerate(steps):
            self.progress(i / len(steps), text)
            self.tool(*cmd)

    def finish(self):
        h = hashlib.md5()
        with open(self.out, 'rb') as f:
            while True:
                b = f.read(1 << 23)
                if not b: break
                h.update(b)
        md5 = h.hexdigest()
        want = EXPECTED_OUT['full' if self.src['lsw2ps2'] else 'two_discs']
        self.log('%s: %d bytes, MD5 %s%s' % (os.path.basename(self.out), os.path.getsize(self.out), md5,
                 '' if not want else ' (matches the release)' if md5 == want else ' (differs from the release %s)' % want))
        if not self.keep: shutil.rmtree(self.work, ignore_errors=True)
        return md5

    def run(self):
        t = time.time()
        self.find_tools()
        self.check_discs()
        self.check_space()
        self.extract()
        self.build()
        md5 = self.finish()
        self.log('Done in %d min %d s: %s' % (*divmod(int(time.time() - t), 60), self.out))
        return md5


def _unpack_part(job):
    path, base, out, names = job
    d = TTDat(path, base)
    for n in names:
        p = os.path.join(out, *n.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f: f.write(d.read(n))
    d.f.close()
    return len(names)


class SetupError(Exception):
    pass


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('--psp', required=True, help='LEGO Star Wars II (PSP, ULUS-10155) ISO')
    a.add_argument('--ps2', required=True, help='LEGO Star Wars: The Video Game (PS2, SLUS-21083) ISO')
    a.add_argument('--lsw2-ps2', help='optional: LEGO Star Wars II (PS2, SLUS-21409) ISO')
    a.add_argument('--out', default='LSW1_PSP.iso')
    a.add_argument('--work', help='scratch folder (default: lsw1_setup_tmp next to the output)')
    a.add_argument('--keep', action='store_true', help='keep the scratch folder')
    a.add_argument('--no-verify', action='store_true', help='skip the MD5 check of the discs')
    o = a.parse_args(argv)
    logf = open(os.path.splitext(os.path.abspath(o.out))[0] + '_setup.log', 'w', encoding='utf-8')

    def log(m, quiet=False):
        logf.write(m + '\n'); logf.flush()
        if not quiet: print(m, flush=True)
    try:
        Setup(o.psp, o.ps2, o.lsw2_ps2, o.out, o.work, o.keep, not o.no_verify, log).run()
    except SetupError as e:
        log('ERROR: %s' % e); return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
