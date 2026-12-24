"""net_wait_clock.py GAME_DIR: how fast the game's clock runs against the PC's while one console waits for the other (every datagram
is lost), for different values of net_tune (net_stream.c).  Needs a NET_TRACE=1 build, SYMS= its blob_symbols.txt."""
import os, sys, time
sys.argv = [sys.argv[0], sys.argv[1], 'clock']
import net_bench as B
def main():
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.environ['SYMS']) if len(l.split()) == 2}
    back = B.keep_settings(); r = B.Relay().start()
    try:
        ps = B.launch(os.path.abspath(sys.argv[1])); p1, p2 = ps
        assert B.connect(ps, S); time.sleep(4); r.link(delay=0.5)

        for polls, long in ((0, 9999), (40, 9999), (80, 9999), (160, 9999), (80, 45)):
            p1.write_u32(S['net_tune'], polls); p1.write_u32(S['net_tune'] + 4, long); time.sleep(0.5)
            r.link(loss=1.0); time.sleep(0.3)           # both wait
            v = []
            for _ in range(2):
                t0, k0, n0 = time.perf_counter(), p1.call('cpu.status')['ticks'], p1.read_u32(S['net_spin_n']); time.sleep(0.7)
                t1, k1, n1 = time.perf_counter(), p1.call('cpu.status')['ticks'], p1.read_u32(S['net_spin_n'])
                v.append(((k1 - k0) / 222e6 / (t1 - t0), (n1 - n0) / (t1 - t0)))
            r.link(delay=0.5); time.sleep(1.5)
            print('polls %4d long %6d: game clock / PC clock %s, turns per second %s' % (polls, long, ['%.2f' % x[0] for x in v], ['%d' % x[1] for x in v]), flush=True)
    finally: B.killmine.killmine(); r.stop(); back()
main()
