"""Issue #152: LSW1's own step, landing and water recordings in LSW1's areas and the Diner (src/lsw1_variants.c own[],
install_lsw1_levels.py OWN_TAKES). PASS/FAIL from memory and the built pspdat.dat.

1. The archive: every L1_FS_... sample of the built audio.cfg plays a file that is LSW1's recording, with LSW1's settings.
2. Each LSW1 place given (diner: by the Cantina's pause menu; title: a new LSW1 game, which starts in the Diner; exit: from
   the LSW1 area before it back to the Diner; areas by number): all 12 samples are loaded; walking and
   jumping plays LSW1's recordings only (L1_FS_... or a second one, FS_...2), never LSW2's.
3. Each LSW2 place given (176, the Cantina, also before anything else unless `title` comes first): walking plays LSW2's, never LSW1's.

  LSW_DAT=<out>/PSP_GAME/USRDIR/pspdat.dat LT_GAME=<out>.iso [LT_SYMBOLS=<work>/.../blob_symbols.txt] \
      tools/venv-mac/bin/python work/lsw1_levels/build/test/check_steps_152.py [title] [diner] [199] [exit] [176]
"""
import collections, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
import gen_sfxset as T
lt = C.lt
sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools'))
import install_lsw1_levels as I
from ttdat import TTDat
SYM = os.environ.get('LT_SYMBOLS') or os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
S = {l.split()[1]: int(l.split()[0], 16) for l in open(SYM) if len(l.split()) == 2}
lt.fast.SYMBOLS = SYM
B = 0x08804000; G = lambda x: x + B
res = []; done = False


def check(name, good, **kw):
    res.append(bool(good)); print('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


# 1. the archive
dat = TTDat(os.environ['LSW_DAT']); low = {n.lower(): n for n in dat.names.values()}
L1 = os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw1')
cfg = {m.group(1).lower(): m for l in dat.read('audio/audio.cfg').decode('latin-1').replace('\r', '').split('\n') for m in [T.RX.match(l)] if m}
l1 = {m.group(1).lower(): m for l in T.lines(os.path.join(L1, 'audio', 'audio.cfg')) for m in [T.RX.match(l)] if m}
path = lambda m: m.group(2).replace('\\', '/').lower() + '.vag'
for n in I.OWN_TAKES:
    a, b = cfg.get('l1_' + n), l1[n]
    ok = bool(a) and dat.read(low[path(a)]) == open(os.path.join(L1, path(b)), 'rb').read()
    check('1. L1_%s is LSW1\'s recording, LSW1\'s settings' % n, ok and T.settings(a.group(3)) == T.settings(b.group(3)))
check('1. samples within the table', len(cfg) <= I.SFX_MAX, samples=len(cfg))

want = sys.argv[1:] or ['diner', '176', '199', 'exit', '246']
title = want[0] == 'title'
lt.stage_launch(); f = lt.attach(); U = f.read_u32
try:
    lt.time.bind(f); f.wait_frames(1000, timeout=90)
    f.press('cross'); f.wait_frames(240); f.press('up'); f.wait_frames(15); f.press('cross'); f.wait_frames(60)
    for k in range(400):                                  # the game select screen: LSW2 (1) or LSW1 (0), New game
        if f.player() > 0x08800000: break
        if U(G(S['lsw1_gs_state'])) == 1 and U(G(S['lsw1_gs_sel'])) != (0 if title else 1): f.press('left' if title else 'right', wait=False)
        elif k % 3 == 0: f.press('cross', wait=False)
        f.wait_frames(12)
    f.wait_frames(150)
    raw = f.read(G(0x31b2c0), 1000 * 64); name, fileno = {}, {}
    for i in range(1000):
        p, fl = struct.unpack_from('<II', raw, i * 64)
        if G(0) < p < 0x0a000000:
            name[i] = f.read(p, 32).split(b'\0')[0].decode('latin-1').lower(); v = fl & 0x7fff; fileno[i] = v - 0x8000 if v & 0x4000 else v
    sid = {n: i for i, n in reversed(sorted(name.items()))}

    def loaded(n):
        bank = struct.unpack('<h', f.read(U(G(0x25d3a4)) + 2 * fileno[sid[n]], 2))[0]
        return bank >= 0 and U(U(G(0x25b120)) + bank * 16 + 4) != 0
    log = []; note = f._note

    def hear(m):
        if m.get('event') == 'log' and 'QQ ' in m.get('message', ''): log.append(int(m['message'].split('QQ ')[1].split()[0], 16))
        note(m)
    f._note = hear
    f.call('log.channel.set', channel='JIT', enabled=True, level='notice')
    f.call('cpu.breakpoint.add', address=G(0x9c40c), enabled=False, log=True, logFormat='QQ {s2:x}')

    def go(where):
        if where == 'diner':
            for _ in range(6):                             # the menu may miss a press: its index is -1 until it is open
                f.press('start'); f.wait_frames(50); idx = U(G(S['lsw1_pd_index']))
                if idx < 20: break
            else: return False
            for _ in range(idx): f.press('down'); f.wait_frames(15)
            f.press('cross'); area = lt.DINER
        elif where == 'title': area = lt.DINER
        elif where == 'exit': area = lt.DINER; f.write_u32(lt.NEXT_LEVEL, 176)   # as every exit does; lsw1_commit_hook makes it 59
        else: area = int(where)
        for k in range(150):
            if where.isdigit() and lt.area(f) != area:
                if area >= 197: f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if area in l['areas']))
                if k % 25 == 0: f.write_u32(lt.NEXT_LEVEL, area)
            f.wait_frames(40)
            if lt.area(f) == area and f.player() > 0x08800000 and U(lt.NEXT_LEVEL) == 0xffffffff: break
            if k % 3 == 2 and lt.area(f) == area: f.press('start', wait=False)
        else: return False
        f.wait_frames(300); return True

    def walk(frames=700):
        del log[:]; t = k = 0
        while t < frames:
            f.stick(*((1, 0), (0, 1), (-1, 0), (0, -1))[k % 4]); f.wait_frames(50); f.press('cross', frames=4, wait=False); f.wait_frames(50)
            t += 100; k += 1
        f.stick(0, 0); f.wait_frames(20)
        c = collections.Counter(name.get((p - G(0x31b2c0)) // 64, '?') for p in log)
        return {n: v for n, v in c.items() if n.startswith(('fs_', 'l1_fs_'))}
    for w in ([] if title else ['cantina']) + want:
        if w not in ('cantina',) and not go(w): check('%s reached' % w, False); continue
        lsw1 = w in ('diner', 'title', 'exit') or (w.isdigit() and int(w) >= 197)
        got = walk(); l2s = {n: v for n, v in got.items() if n in I.OWN_TAKES}; own = {n: v for n, v in got.items() if n.startswith('l1_')}
        if lsw1:
            miss = [n for n in I.OWN_TAKES if not loaded('l1_' + n)]
            check('2. %s: all 12 loaded' % w, not miss, missing=miss, state=U(G(S['lsw1_sfxset_state'])))
            check('2. %s: only LSW1\'s recordings play' % w, own and not l2s, heard=got)
        else: check('3. %s: only LSW2\'s recordings play' % w, l2s and len(l2s) == len(got), heard=got)
    done = True
finally:
    print('RESULT', 'PASS' if done and all(res) else 'FAIL', flush=True)
    f.kill()
