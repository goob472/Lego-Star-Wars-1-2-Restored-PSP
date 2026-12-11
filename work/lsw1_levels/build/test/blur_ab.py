"""blur on / off in the race: same seconds, window pictures"""
import sys; sys.argv = ['x']
exec(open('newrules.py').read().split("for a in sys.argv[1:]")[0])
if warp(226):
    for k in range(6):
        time.sleep(1.5)
        W(0x25ad38, 0xffffffff); time.sleep(.3); lt.shot(f, 'ab_%d_on' % k)
        W(0x25ad38, 0xfffffffe); time.sleep(.3); lt.shot(f, 'ab_%d_off' % k)
        c = P(0); print(k, 'P1 pos', lt.pos(f), 'state', f.read(c + 0xd7d, 1)[0], 'dead', f.read(c + 0x29b, 1)[0], 'alpha %.1f' % F(SYM['bl_a']), 'draw flags', hex(U(c + 0x208)), hex(U(c + 0x20c)), 'cam', [round(F(0x2dbdd0 + 4 * i), 1) for i in range(3)], flush=True)
W(0x25ad38, 0xffffffff); print('DONE'); __import__('killmine').killmine()
