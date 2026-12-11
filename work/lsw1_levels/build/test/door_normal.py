"""Kamino_D: unlock r4_door1 / c3_door1 as their panels do; far away they must stay shut, open when the player is near, shut again when gone."""
import sys; sys.argv = ['x']
exec(open('newrules.py').read().split("for a in sys.argv[1:]")[0])
if warp(245):
    A = U(0x25c4a0); n = U(A + 0x1cc); L = U(A + 0x250); c = P(0)
    for i in range(n):
        o = U(L + 4 * i); fl = U(o + 0x70); t = SYM['tab'] + 40 * 0
        w = None
        for k in range(U(SYM['ntab'])):
            for sz in (24,):
                q = SYM['tab'] + sz * k
                if U(q) == o: w = f.read(q + 20, 1)[0]
        if not w or not w & 32: continue
        pos = [F(o + 0x10 + 4 * k) for k in range(3)]
        st = lambda: ('state %d' % U(o + 0x24), hex(f.read(o + 0x8b, 1)[0]), 'opens by %d, shuts %d' % (f.read(o + 0x77, 1)[0], f.read(o + 0x76, 1)[0]))
        home = lt.pos(f); print('obstacle', i, [round(x, 2) for x in pos], 'flags', hex(fl), 'range', round(F(o + 0x40), 2), 'state', st())
        f.write(o + 0x8b, bytes([f.read(o + 0x8b, 1)[0] & 0xfd])); time.sleep(3); print('  unlocked, player away:', st())
        for s in range(40):
            for k in range(3): WF(c + 0x6c + 4 * k, pos[k] + (0.5 if k != 1 else 0.1))
            time.sleep(0.05)
        print('  player at the door:', st()); time.sleep(1.5); print('  a little later', st())
        for s in range(60):
            for k in range(3): WF(c + 0x6c + 4 * k, home[k])
            time.sleep(0.05)
        time.sleep(2); print('  gone again:', st(), flush=True)
print('DONE'); __import__('killmine').killmine()
