"""Characters' own sounds, by ear (hear.py): R2-D2 and R4-P17 hovered in silence in the Diner (#152), because a character that
takes its settings over from another file lost its list of own sounds (lsw1_chars_install.py inherit_misc).

  1. archive: no LSW1 copy, and no LSW2 character LSW1's levels use, has lost the list;
  2. each NAME comes to the Diner as a guest (bought); every sound of its list is loaded;
  3. player 1 takes it over, jumps, jumps twice, holds jump (hover), attacks, moves: each sound of its list that the game asks
     for is in the recording (alone in the mix). An astromech must have asked for R2Thrust, and it sounds as long as it hovers.

  LSW_DAT=<out>/PSP_GAME/USRDIR/pspdat.dat LT_GAME=<out>.iso [LT_SYMBOLS=...] \
      tools/venv-mac/bin/python work/lsw1_levels/build/test/check_chars_heard.py REC.wav [l1r2d2 l1r4_p17 ...]
  REC.wav @241 r4_p17: the same for a character of that area. 1b. Everybody in the area has his own sounds loaded, and so has the
  grapple (ZipUp). @205 (Gungan_A): the Kaadu bark and growl, never sooner than 1.5 s after the last with one of them there (LSW1 0x28caf8).
"""
import re, struct, sys
import numpy as np
import hear
G = hear.G; lt = hear.lt; res = []
LSW2_IN_LSW1 = ('r4_p17', 'wookie')


def check(name, good, **kw):
    res.append(bool(good)); print('%-62s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def sounding(ear, name, t0, t1, each=1):
    """seconds between two clock values in which a loop is in the output: any part of it may be playing, so parts are looked for.
    each: only every so many of its 0.14 s pieces are looked at"""
    s, hz = ear.take(name); m = re.search(r'(?i)pitch_rnd\s+([\d.]+)', ear.cfg[name].group(3)); turn = max(0.004, 1.1 * float(m.group(1)) if m else 0)
    a = ear.audio(t0 * hear.TICK + ear.off, t1 * hear.TICK + ear.off).mean(1); n = 6000; got = 0
    parts = [s[m:m + 700] for m in range(0, max(1, min(len(s), int(4 * hz)) - 700), 350)]
    for i in range(0, len(a) - n, each * n): got += each * any(hear.find(a[i:i + n], p, hz, turn)[0] >= 0.6 for p in parts)
    return got * n / hear.RATE


def moves(f, ear):
    """hover three times (jump held), jumps, attacks on the ground and from jumps, a walk; returns when jump was held"""
    hold = []
    for k in range(3):
        t0 = ear.clock(); f.call('input.buttons.send', buttons={'cross': True}); f.wait_frames(110)
        f.call('input.buttons.send', buttons={'cross': False}); hold.append((t0, ear.clock())); f.wait_frames(50)
        for b in 'square', 'square', 'square', 'circle': f.press(b, frames=6); f.wait_frames(25)
        for w in (14, 22):                               # attacks from a jump and from a double jump
            f.press('cross', frames=6); f.wait_frames(w); f.press('square', frames=6); f.wait_frames(70)
            f.press('cross', frames=6); f.wait_frames(w); f.press('cross', frames=6); f.wait_frames(w - 8); f.press('square', frames=6); f.wait_frames(90)
        hear.circle(f, 1)
    return hold


args = sys.argv[1:]; area = next((a[1:] for a in args if a.startswith('@')), None); who = [a for a in args[1:] if a[0] != '@'] or ['l1r2d2', 'l1r4_p17']
ear = hear.launch(args[0], music=False); f = ear.f; U = f.read_u32; done = False
try:
    text = {n.split('/')[-1][:-4]: ear.dat.read(ear.low[n]).decode('latin-1') for n in ear.low if n.startswith('chars/') and n.endswith('.txt')}
    misc = lambda t: [x.lower() for x in re.findall(r'(?i)sfx_misc="([^"]*)"', t)][:6]
    lost = []
    for k, t in text.items():
        b = re.search(r'(?i)txt_file\s*=\s*"([^"]+)"', t)
        if b and (k.startswith('l1') or k in LSW2_IN_LSW1) and not misc(t) and misc(text.get(b.group(1).lower(), '')): lost.append(k)
    check('1. no character lost its own sounds', not lost, lost=lost)
    hear.new_game(f); ear.listen(); nm = hear.names(f); hear.buy(f, who)
    if not hear.go(f, area or 'diner'): raise SystemExit('area not reached')
    rec = lambda n: U(U(U(G(0x25bec8)) + 0x20) + next(i for i in nm if nm[i] == n) * 0x48 + 32)
    raw = lambda i: U(G(hear.TAB) + i * 64 + 4)

    def own(n):
        ids = []
        for i in struct.unpack('<6h', f.read(rec(n) + 212, 12)):
            if i < 0: break
            ids.append(i)
        return ids

    def loaded(i):
        b = struct.unpack('<h', f.read(U(G(0x25d3a4)) + 2 * (raw(i) & 0x7fff), 2))[0]
        return b >= 0 and U(U(G(0x25b120)) + b * 16 + 4) != 0
    kind = {'padmepilot': ('ami_death', 'ami_hurt'), 'padmeuptheduff_mustafar': ('ami_death', 'ami_hurt')}      # (+224 dies, +226 hurt)
    kind.update({n: ('droiddie01', None) for n in ('slave1', 'wookieflyer') * bool(area) + ('naboostarfighter_blue', 'naboostarfighter_lime', 'jedistarfighter_red_ep3',
                 'jedistarfighter_yellow_ep3', 'royalnaboostarship', 'tradefederationlandingship', 'aat', 'att', 'mtt', 'jedistarfighter', 'naboostarfighter', 'republicatte', 'dwarfspiderdroid', 'dookusspeeder', 'geonosianfighter')})
    has = {n: tuple(ear.name.get(i) for i in struct.unpack('<2h', f.read(rec(n) + 224, 4))) for n in kind}
    check('1c. hurt and death sounds LSW1 gives by kind', all(has[n][0] == a and b in (None, has[n][1]) for n, (a, b) in kind.items()), wrong={n: has[n] for n in kind if has[n][0] != kind[n][0] or kind[n][1] not in (None, has[n][1])})
    if area:
        for _ in range(8):                               # after the opening scene
            if len(hear.people(f)) > 2: break
            f.press('start', wait=False); f.wait_frames(200)
        for _ in range(4):
            if not f.menu_depth(): break
            f.press('start'); f.wait_frames(60)
        every = lambda n: own(n) + [i for i in struct.unpack('<5h', f.read(rec(n) + 224, 10)) if i >= 0]      # with dies, hurt, engine, shot, step
        lack = {n: [ear.name.get(i, i) for i in every(n) if not loaded(i)] for n in {p[1] for p in hear.people(f)} if n}
        check('1b. %s: everybody\'s own sounds are loaded' % area, not any(lack.values()), here=sorted(lack), missing={k: v for k, v in lack.items() if v})
        zipup = next(i for i, n in ear.name.items() if n == 'zipup'); check('1b. %s: the grapple\'s sound is loaded' % area, loaded(zipup))
        if not any(a in nm.values() for a in args[1:]): who = []
    if area == '205':
        for _ in range(12):                              # they come some way into the level
            if any(p[1] == 'kaadu' for p in hear.people(f)): break
            f.wait_frames(150); hear.walk(f, 200)
        ear.start(); hear.walk(f, 200); ear.calibrate(ear.stop()); calls = ('kaadubark', 'kaadugrowl')
        ear.solo(calls); f.wait_frames(100); t0 = ear.clock(); ear.start(); n = []
        for _ in range(20): n.append(sum(p[1] == 'kaadu' for p in hear.people(f))); f.wait_frames(60)
        ev = ear.stop(); secs = (ear.clock() - t0) * hear.TICK / hear.RATE; h = ear.identify(ev, {c: ear.take(c) for c in calls}); ok = [x for x in h if x.sure >= 0.5]; at = sorted(e[1] for e in ev if e[0] in calls); gaps = [round((b - a) * hear.TICK / hear.RATE, 2) for a, b in zip(at, at[1:])] or [0]
        check('3. the Kaadu bark and growl', len(ok) >= 3 and len({x.take for x in ok}) == 2 and (max(n) > 1 or 1.4 <= min(gaps) < 3.2), shortest=min(gaps, default=0), heard=len(ok), of=len(h), kaadu='%d to %d' % (min(n), max(n)), seconds=round(secs))
        ear.solo(None)
    calibrated = False
    for n in who:
        for _ in range(20):                              # guests come and go
            if any(p[1] == n for p in hear.people(f)): break
            f.wait_frames(240)
        else: check('%s is here' % n, False); continue
        ids = own(n)
        named = misc(text[n]) or misc(text.get((re.findall(r'(?i)txt_file\s*=\s*"([^"]+)"', text[n]) or ['-'])[0].lower(), ''))
        if named and named[0] in ('jj_howrude', 'tc_vla'): print('   %s: neither game has a sample %s' % (n, named[0])); continue
        check('2. %s: own sounds loaded' % n, ids and all(loaded(i) for i in ids), own=[ear.name[i] for i in ids], missing=[ear.name[i] for i in ids if not loaded(i)])
        listed = set(named)
        c = hear.become(f, (n,)) if area else hear.tag(f, n); check('   %s: taken over' % n, c)
        if not c: continue
        if not calibrated:
            ear.start(); f.press('cross'); f.wait_frames(60); hear.walk(f, 200); ear.calibrate(ear.stop()); calibrated = True
        group = {x for x in ear.name.values() if any(x.rstrip('0123456789') == y.rstrip('0123456789') for y in listed)} | listed
        loops = {x for x in group if x in ear.cfg and re.search(r'(?i)\bloop', ear.cfg[x].group(3))}; heard = {}; asked = set(); every = set()
        for part in (loops, group - loops):              # a loop would cover the short sounds
            if not part: continue
            ear.solo(part); f.wait_frames(120); ear.start(); begun = ear.clock(); hold = moves(f, ear); end = ear.clock(); ev = ear.stop()
            every |= set(ear.asked); asked |= {x for x in ear.asked if x in part}
            for x in sorted(asked & part):
                if x in loops: heard[x] = '%.1f s' % sounding(ear, x, begun, end, 6); continue
                s, hz = ear.take(x); s = s[:int(hz * 0.4)]; mine = [e for e in ev if e[0] == x]
                heard[x] = round(max((h.sure for h in ear.identify(mine[:8], {x: (s, hz)})), default=0.0), 2)
            if 'r2thrust' in part:
                long = [round(sounding(ear, 'r2thrust', *h), 1) for h in hold]
                check('3. %s: the hover sound lasts' % n, max(long) >= 0.8, seconds=long)
        if n == 'l1grievous': check('3. l1grievous: his own jump attacks, not everybody\'s', asked & {'grievjumpslam', 'grievx2slam'} and not {'jumplunge', 'jumpslam', 'jp_oq_backf'} & every)
        if asked: check('3. %s: every own sound asked for is heard' % n, all(float(str(v).split()[0]) >= 0.5 for v in heard.values()), heard=heard)
        else: print('   %s: none of his sounds came up in these moves' % n)
        ear.solo(None); f.wait_frames(30)
    done = True
finally:
    print('RESULT', 'PASS' if done and res and all(res) else 'FAIL', flush=True); f.kill()
