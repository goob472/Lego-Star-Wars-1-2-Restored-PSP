"""Issue #68: LSW1's natively installed characters play their own animations (the Kaadu crossing Gungan_A slid along
in its bind pose). Three things kept them still (LSW1-PSP/PORT_NOTES.md, "LSW1 characters' own animations"):
  1. our .fpk packs stored 0 as checksum, and the loader (BOOT 0x82b4) refuses a pack whose checksum is wrong;
  2. LSW2's engine loads only the animations a .txt declares with an action line (0x1958ac); LSW1's .txt has none;
  3. the character loader relocates an animation only when its byte +0x12 is 0 (an ANI4 flag); in LSW1's version-2
     files that byte is the channel count, so they were never relocated (src/lsw1_anim.c).
Static part: every .fpk in the built game passes the loader's checksum; the Kaadu's and the Falumpaset's .txt carry
an action for each of their animations.
Run part: new game -> Gungan_A (where the spawner sends the Kaadu and the Falumpaset across the path), then 25 s of
breakpoints on the character sampler 0x1cb38 (a1 = the animation): the Kaadu's own (version-2 header: 28 bones, 9
channels) and the Falumpaset's (24 bones) must be among the animations sampled, and the emulator must keep running.
usage: python anim_native.py   (LT_PORT selects the worker)"""
import json, os, struct, sys
import time as rt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
sys.argv = [sys.argv[0], 'gungan_a', '0']
import probe_chars as P
import fpk
from ttdat import TTDat
C = P.C; lt = C.lt; B = 0x08804000
ok = True


def check(name, cond, extra=''):
    global ok
    ok &= bool(cond); print('%-60s %s %s' % (name, 'ok' if cond else 'FAIL', extra), flush=True)


dat = TTDat(os.environ.get('LSW_DAT', os.path.expanduser('~/dev/lsw-out/LSW1-2-Restored/PSP_GAME/USRDIR/pspdat.dat')))
names = [n for n in dat.names.values() if n.endswith('.fpk')]
bad = [n for n in names if struct.unpack_from('<I', dat.read(n), 12)[0] != fpk.checksum(dat.read(n))]
check('every .fpk passes the loader checksum', not bad, '%d packs, bad %s' % (len(names), bad[:5]))
for ch, anims in (('kaadu', ('walk', 'run', 'idle', 'tiptoe')), ('falumpaset', ('run', 'idle'))):
    t = dat.read('chars/%s/%s.txt' % (ch, ch)).decode('latin-1').replace('\r', '').lower()
    have = [a for a in anims if ('anim_start="%s"\naction=' % a) in t]
    check('%s.txt: an action for each animation' % ch, len(have) == len(anims), '%s of %s' % (have, anims))

WANT = {28: 'Kaadu', 24: 'Falumpaset'}
seen = {}; n = 0
f = C.start()
try:
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
    f.write_u32(S['from_diner'], P.lvl['id']); f.write_u32(lt.NEXT_LEVEL, P.aid)
    check('Gungan_A loaded', lt.wait_area(f, P.aid, 150, presses_max=0))
    for k in range(80):
        f.wait_frames(15)
        if any(c['live'] and c['name'] == 'Kaadu' for c in P.chars_now(f)): break
    f.pausing = True; f.call('cpu.breakpoint.add', address=B + 0x1cb38, enabled=True); rt.sleep(0.3)
    t0 = rt.time(); f.ws.settimeout(1)
    while rt.time() - t0 < 25 and n < 4000 and len(seen) < len(WANT):
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        n += 1
        r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
        h = f.read(g['a1'], 8)
        if h[:4] != b'4INA':
            nb, chn = struct.unpack_from('<2H', h, 4)
            if chn == 9 and nb in WANT: seen[nb] = round(struct.unpack_from('<f', h, 0)[0], 1)
        f._send('cpu.resume', {})
    f.call('cpu.breakpoint.remove', address=B + 0x1cb38)
    for k in range(20):     # a hit can still be queued from the last resume: let the CPU run before leaving pause mode
        try:
            while True: f.ws.recv()
        except Exception: pass
        if not f.call('cpu.status').get('stepping'): break
        f._send('cpu.resume', {}); rt.sleep(0.2)
    f.ws.settimeout(10); f.pausing = False
    f.wait_frames(120)
    for nb, who in WANT.items():
        check('%s: its own animation is sampled (version 2, %d bones)' % (who, nb), nb in seen, 'frames %s' % seen.get(nb))
    check('still running', f.read_u32(lt.NEXT_LEVEL) is not None and lt.area(f) == P.aid, 'samples %d' % n)
except Exception as e:
    check('run', False, repr(e)[:300])
finally:
    __import__('killmine').killmine()
print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
