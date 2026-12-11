"""Co-op bounty mission with the 45 s story crawl left to run: who raises the network error (0x207120) on each console?
usage: coop_crawl_trace.py OUT has   (clients launched by coop.py)"""
import os, sys, json, time, struct
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "coop_unlock_test.py"), encoding="utf-8").read().split("if want:")[0]
exec(compile(src, "coop_unlock_test:head", "exec"))
until(lambda: p1.menu_depth() > 0 and p2.menu_depth() > 0, 20, "menu on both")
time.sleep(1.5); p1.press("cross"); time.sleep(1.5); p2.press("cross")
until(lambda: p1.flag() == 1 and p2.flag() == 1, 60, "both in the mission")
def peers(f):
    m = f.read_u32(0x262868 - 0x6930); o = []
    if not m: return 'no manager'
    if m > B_: m -= B_
    now = f.read_u32(TIME)
    for k in range(20):
        q = m + 0xd3c + k * 0xe40
        if not f.read_u32(q + 0xe3c): continue
        b = f.read(q + 0x528, 0x900); n = sum(1 for j in range(64) if struct.unpack_from('<I', b, j * 0x24 + 0x20)[0])
        o.append(dict(peer=k, silent_ms=(now - f.read_u32(q + 0xe38)) & 0xffffffff, unacked=n))
    return dict(limit=f.read_u32(0x25bf48), peers=o)
TIME = 0x25bf58
SE = B_ + 0x207120
for f in ps: f.pausing = True; f.call('cpu.breakpoint.add', address=SE, enabled=True, log=False)
L = [{"name": l.split()[1], "a": int(l.split()[0], 16)} for l in open(os.path.join(HERE, "..", "..", "..", "inject", "out_lsw1", "blob_symbols.txt")) if len(l.split()) == 2]
sm = {x["name"]: x["a"] for x in L}
t0 = time.time(); hit = [None, None]; tick = 0; lp = 0
for f in ps: f.ws.settimeout(0.2)
while time.time() - t0 < 75 and not all(hit):
    if time.time() - tick > 10:
        tick = time.time()
        0 and print('%.0fs' % (tick - t0), [os.popen('powershell -NoProfile -Command "(Get-Process PPSSPPWindows64 | Measure-Object CPU -Sum).Sum"').read().strip()], flush=True)
    if 'poll' in sys.argv and not any(hit) and time.time() - lp > 1:
        lp = time.time()
        for f in ps: f.ws.settimeout(10)
        print('%.0fs' % (lp - t0), [round(f.read_f32(0x25d728), 1) for f in ps], [f.read_u32(0x25c470) for f in ps], [area(f) for f in ps], [peers(f) for f in ps], flush=True)
        for f in ps: f.ws.settimeout(0.2)
    for i, f in enumerate(ps):
        if hit[i]: continue
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get("event") == "cpu.stepping":
            f.ws.settimeout(10); r = f.call("cpu.getAllRegs")
            g = dict(zip(r["categories"][0]["registerNames"], r["categories"][0]["uintValues"]))
            st_ = struct.unpack("<160I", f.read(g["sp"] - B_ if g["sp"] < B_ else g["sp"], 640))
            hit[i] = True
            print("P%d error at %.1fs code %d ra %#x" % (i + 1, time.time() - t0, g["a2"], g["ra"] - B_), "stack", [hex(x - B_) for x in st_ if B_ < x < B_ + 0x2189c0 and not x & 3][:14], "max wait", f.read_u32(sm["net_sync_max_ms"]), peers(f), flush=True)
            # network manager peers: time since the last packet, unacknowledged messages
            f.call('cpu.breakpoint.remove', address=SE); f._send("cpu.resume", {}); f.ws.settimeout(0.2)
for f in ps: f.ws.settimeout(10)
for i, f in enumerate(ps):
    try: print("P%d status" % (i + 1), f.call("cpu.status").get("stepping"), "area", area(f), "state", f.read_u32(0x3ace18), "err", f.read_u32(0x3ace4c), "frame", f.read_u32(0x25c0e4), "crawl t", round(f.read_f32(0x25d728), 1), "fade", f.read_f32(0x25d72c), "loaded", f.read_u32(0x25c470), "max wait", f.read_u32(sm["net_sync_max_ms"]), flush=True)
    except Exception as e: print("P%d status failed" % (i + 1), repr(e)[:150], flush=True)
print("crawl trace done", hit, "%.1fs" % (time.time() - t0), flush=True)
