"""Watch a live co-op session (ports 45001/45002) read-only: crashes, BH flag, and position desync.
Prints a line only when something changes or goes wrong. Usage: coop_watch.py SECONDS"""
import sys, time, json
sys.path.insert(0, ".")
from fast import Fast, Crash
end = time.time() + float(sys.argv[1])
ps = [Fast.attach(45001), Fast.attach(45002)]
def pos(f, i):
    c = f.read_u32(0x2498dc + 4 * i)
    return tuple(round(f.read_f32(c + 0x90 + 4 * k), 1) for k in range(3)) if c else None
last = None; worst = 0
while time.time() < end:
    try:
        st = []
        for f in ps:
            f.check()
            st.append((f.flag(), f.menu_depth(), pos(f, 0), pos(f, 1)))
        # desync: same player's position differs between the two clients by > 1.5 m (ignoring loading)
        d = 0
        for i in (2, 3):
            a, b = st[0][i], st[1][i]
            if a and b: d = max(d, max(abs(x - y) for x, y in zip(a, b)))
        key = (st[0][0], st[1][0], st[0][1], st[1][1], d > 1.5)
        if key != last:
            print(time.strftime("%H:%M:%S"), "flag p1/p2", st[0][0], st[1][0], "menu", st[0][1], st[1][1],
                  "desync %.1f m" % d if d > 1.5 else "in sync", "P1@", st[0][2], "P2@", st[0][3], flush=True)
            last = key
    except Crash as e:
        print(time.strftime("%H:%M:%S"), "CRASH", e, flush=True); break
    except Exception as e:
        print(time.strftime("%H:%M:%S"), "watch error", repr(e)[:200], flush=True); time.sleep(2)
    time.sleep(2)
print("watch ended", flush=True)
