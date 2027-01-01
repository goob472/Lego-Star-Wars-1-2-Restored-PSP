"""Issue #185: LSW1's three releases in the build, without a disc: made-up folders whose files have the right names and sizes (empty, sparse).
  1. which release a disc is, and what is said about one that is not whole
  2. another disc in a work folder with finished stages: all of them are done again
  3. the co-op lobby's letter, normal and HD
  4. where LSW1's tables lie (lsw1elf.py), an unknown program
  5. of several depth lift tables the one for the scene is taken, damaged ones are not; a new one of any release makes the scene again
    python tools/check_releases_185.py"""
import hashlib, json, os, shutil, struct, subprocess, sys, tempfile, types, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, '..', 'LSW1-PSP', 'tools')]
import full_build as FB, lifts, lsw1elf
bad = []


def check(what, ok, seen=''):
    print('%-6s %s%s' % ('PASS' if ok else 'FAIL', what, '' if ok else '   ' + str(seen)))
    if not ok: bad.append(what)


def folder(top, name, files):
    d = os.path.join(top, name); os.makedirs(d)
    for f, n in files.items():
        p = os.path.join(d, f); open(p, 'wb').close()
        if os.name == 'nt': subprocess.run(['fsutil', 'sparse', 'setflag', p], capture_output=True)      # else each GAME.DAT takes 600 MB there
        with open(p, 'r+b') as h: h.truncate(n)
    return d


def elf(start):
    """a program with one section, .data at start"""
    names = b'\0.data\0.shstrtab\0'; off = 52; so = off + len(names)
    sec = lambda *a: struct.pack('<10I', *a)
    return b'\x7fELF' + bytes(28) + struct.pack('<I', so) + bytes(12) + struct.pack('<2H', 3, 2) + names + sec(*[0] * 10) + sec(1, 1, 3, start, 0, 16, 0, 0, 4, 0) + sec(7, 3, 0, 0, off, len(names), 0, 0, 1, 0)


def main():
    top = tempfile.mkdtemp(); L = [FB.DISCS['lsw1_ps2']] + FB.DISCS['lsw1_ps2']['also']; full = lambda d: {f: n for f, (n, _h) in d['files'].items()}
    try:
        dirs = [folder(top, 'd%d' % i, full(d)) for i, d in enumerate(L)]; of = lambda d: FB.release('lsw1_ps2', FB.folder_size(d))['title']
        for d, p in zip(L, dirs): check('told apart: ' + d['title'], of(p) == d['title'], of(p))
        other = {'lsw2_psp': folder(top, 'psp', {}), 'lsw2_ps2': folder(top, 'ps2', {})}
        def build(p, work=None): return FB.Build(types.SimpleNamespace(lsw2_psp=other['lsw2_psp'], lsw2_ps2=other['lsw2_ps2'], lsw1_ps2=p, work=work or os.path.join(top, 'w'), out=os.path.join(top, 'out'), stage=None, until=None, dev=True, hd=False), log=said.append)
        said = []
        for what, files, want in (('Europe without GAME.DAT', {'SLES_531.94': 3170488}, ('Europe', 'GAME.DAT not found')), ('Greatest Hits, short GAME.DAT', {'SLUS_210.83': 3182600, 'GAME.DAT': 5}, ('Greatest Hits', 'GAME.DAT is 5 bytes')),
                                  ('Greatest Hits without GAME.DAT', {'SLUS_210.83': 3182600}, ('Greatest Hits', 'GAME.DAT not found')), ('1.01 with the data of 2.00', {'SLUS_210.83': 3170744, 'GAME.DAT': 615527160}, ('SLUS-21083)', 'GAME.DAT is 615527160')),
                                  ('a changed program', {'SLUS_210.83': 7, 'GAME.DAT': 605460408}, ('SLUS-21083)', 'SLUS_210.83 is 7 bytes')), ('nothing of it', {}, ('SLUS-21083)', 'SLUS_210.83 not found'))):
            p = folder(top, what.replace(' ', '_'), files)
            try: build(p).check_disc('lsw1_ps2', p); e = 'no error'
            except FB.BuildError as x: e = str(x)
            check('not whole: ' + what, all(w in e for w in want), e)
        # stages that only say that they ran
        ran = []
        class Stub(FB.Build): pass
        for st in FB.STAGES: setattr(Stub, 'st_' + st, lambda self, st=st: ran.append(st) or ({'lsw1_ps2': of(self.discs['lsw1_ps2'])} if st == 'discs' else {}))
        FB.fastlib = lambda log=None: True; FB.check_out = lambda out: None
        def go(i, stage=None):
            ran.clear(); said.clear(); b = build(dirs[i]); b.__class__ = Stub; b.a.stage = stage; b.go(); return list(ran)
        check('a new work folder: every stage', go(0) == FB.STAGES, ran); check('the same disc again: none', go(0) == [], ran)
        os.remove(os.path.join(top, 'w', 'stage_assemble.done')); os.remove(os.path.join(top, 'w', 'stage_iso.done'))
        check('a stop at assemble, then the European disc: every stage, and it says so', go(2) == FB.STAGES and any('another disc' in x for x in said), (ran, said))
        check('finished, then Greatest Hits: every stage', go(1) == FB.STAGES, ran); check('--stage lsw1 with another disc: every stage', go(0, 'lsw1') == FB.STAGES, ran)
        check('--stage lsw1 with the same: from there', go(0, 'lsw1') == FB.STAGES[FB.STAGES.index('lsw1'):], ran)
        m = os.path.join(top, 'w', 'stage_discs.done'); j = json.load(open(m)); j['lsw1_ps2'] = 'ok'; json.dump(j, open(m, 'w'))
        check('a work folder from before: it was 1.01', go(0) == [] and go(2) == FB.STAGES, ran)
        for i, (d, letters) in enumerate(zip(L, ('WH', 'GJ', 'EF'))):
            b = build(dirs[0]); w = os.path.join(b.root, 'LSW1-PSP', 'work'); os.makedirs(w, exist_ok=True)      # the disc named now is 1.01: what the levels were made from counts
            with open(os.path.join(w, 'lsw1_SLUS_210.83.elf'), 'wb') as h: h.truncate(next(iter(d['files'].values()))[0])
            got = [b.disc_eboot(b'..STAR%cNT0\0..' % c) for c in b'WH']; check('lobby letters %s: %s' % (letters, d['title']), got == [b'..STAR%cNT0\0..' % c for c in letters.encode()], got)
        for bin_ in (b'nothing', b'STARWNT0\0STARWNT0\0'):
            try: b.disc_eboot(bin_); e = ''
            except FB.BuildError as x: e = str(x)
            check('no or two lobby names: refused', bool(e))
        for start, add in ((0x33b100, (0, 0)), (0x33cf80, (0x1ea0, 0x1e80)), (0x33b080, (-0x80, -0x80))):
            f = lsw1elf.at(elf(start)); check('tables at %#x' % start, (f(0x35f5b8) - 0x35f5b8, f(0x33b200) - 0x33b200) == add, (hex(f(0x35f5b8)), hex(f(0x33b200))))
        check('Europe: the music table is a little further back', lsw1elf.at(elf(0x33b080))(0x367a70) == 0x367a00)
        try: lsw1elf.at(elf(0x33b104)); e = ''
        except SystemExit as x: e = str(x)
        check('an unknown program is refused', 'not known' in e, e)
        lifts.KEPT = k = os.path.join(top, 'lifts'); os.makedirs(k); t = lambda key: zlib.compress(json.dumps(dict(key=key, times=[], marks=[], parts=[], left=[0, 0, 0.0, 0, 8 if key != 'c' else 0])).encode())
        for n, b in (('a.lifts', t('a')), ('a@eu.lifts', t('b')), ('a@gh.lifts', b'broken'), ('a@x.lifts', zlib.compress(b'[1]')), ('ab.lifts', t('c'))):
            with open(os.path.join(k, n), 'wb') as h: h.write(b)
        check('lifts: each scene its own table', lifts.kept('A.gsc', 'a') is not None and lifts.kept('a.gsc', 'b') is not None and lifts.finished('a', 'b') == 8)
        check('lifts: none for another scene, nor that of another area', lifts.kept('a.gsc', 'z') is None and lifts.kept('a.gsc', 'c') is None and lifts.kept('q.gsc', 'a') is None)
        class Nothing(types.ModuleType):                          # instead of the tables these read from LSW1's program as they are imported
            def __getattr__(self, n):
                if n.startswith('__'): raise AttributeError(n)
                return type('Empty', (dict,), {'__call__': lambda self, *a: self})()
        for m in ('lsw1_levels', 'lsw1_cuttab', 'lsw1_chartab'): sys.modules[m] = Nothing(m)
        import install_lsw1_levels as I, gen_disp; gsc, out = os.path.join(top, 'a.gsc'), os.path.join(top, 'a.psc'); done = []
        def build_scene(g, t, o, near): done.append(g); open(o, 'wb').close()
        gen_disp.build_scene = build_scene; open(gsc, 'wb').close(); far = os.path.getmtime(os.path.join(k, 'ab.lifts')) + 1000; old = lambda: [os.utime(os.path.join(k, n), (1e9, 1e9)) for n in os.listdir(k)]
        old(); first = I.gen_psc((gsc, out))[1]; os.utime(out, (far, far)); check('a scene that is made is kept', (first, I.gen_psc((gsc, out))[1]) == ('ok', 'cached') and len(done) == 1, (first, done))
        for n, want in (('a.lifts', 'ok'), ('a@gh.lifts', 'ok'), ('a@eu.lifts', 'ok'), ('ab.lifts', 'cached')):
            old(); os.utime(out, (far, far)); os.utime(os.path.join(k, n), (far + 9, far + 9)); r = I.gen_psc((gsc, out))[1]; check('a new %s: a.gsc %s' % (n, want), r == want, r)
    finally: shutil.rmtree(top, ignore_errors=True)
    print('RESULT:', 'FAIL %s' % bad if bad else 'ALL PASS'); return bool(bad)


if __name__ == '__main__': sys.exit(main())
