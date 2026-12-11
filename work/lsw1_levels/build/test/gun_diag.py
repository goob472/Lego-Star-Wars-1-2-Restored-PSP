"""Gunship: do enemies die, who kills them, hearts?"""
import sys; sys.argv = ['x']
exec(open('newrules.py').read().split("for a in sys.argv[1:]")[0])
for a in (265, 266):
    if not warp(a): continue
    n0 = U(SYM['l1v_heart_n']) & 0xff; t = time.time(); last = None; f.hold('square', True)
    while time.time() - t < 60:
        for i in range(2):
            if P(i): f.write(P(i) + 0xf35, bytes([2]))
        v = (len(bad()), (U(SYM['l1v_heart_n']) & 0xff) - n0)
        if v != last: print(a, round(time.time() - t, 1), 'alive', v[0], 'hearts', v[1], 'pos', lt.pos(f), 'act', S16(P(0) + 0x4e), flush=True); last = v
        time.sleep(.5)
    f.hold('square', False)
print('DONE'); __import__('killmine').killmine()
