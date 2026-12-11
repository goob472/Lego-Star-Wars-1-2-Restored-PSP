"""Co-op Bounty Hunter gate: whose Han Solo (28) / Greedo (165) unlocks count?
usage: coop_unlock_test.py OUT has|hasnot [mission]
 has     only the HOST has both characters -> the menu must open on BOTH consoles
 hasnot  only the GUEST has both characters -> the menu must open on NEITHER, the session stays healthy
 mission (with has) start mission 1 and play 20 s in it
Both clients already launched (coop.py launch) with a save that has both characters. The unlocks of one console are
taken away before the co-op connection is made. Every check reads memory; the teleport is done on one aligned frame."""
import os, sys
SIDE = sys.argv[2]; MISSION = "mission" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "coop_checks.py"), encoding="utf-8").read()
setup, rest = src.split("def lobby(f):", 1)
join, checks = rest.split("# ---- A: bounty table", 1)
exec(compile(setup, "coop_checks:setup", "exec"))
IDS = (28, 165)
SAVE, LIST, COUNT, BONUS, EXTRA = 0x36e880, 0x24a37c, 0x25df18, 0x381f60, 0x24a4b8


def ulist(f):
    b = f.read(LIST, 0x100); out = []
    for i in range(0x80):
        v = struct.unpack_from("<h", b, i * 2)[0]
        if v == -1: break
        out.append(v)
    return out


def has(f, cid):
    """the same test as the game's 0xff7a0 (list, then the extras)"""
    if cid in ulist(f): return 3
    ex = f.read(EXTRA, 133)
    if cid in ex:
        i = ex.index(cid)
        if f.read(BONUS, 1)[0]: return 0
        return 4 if (f.read_u32(BONUS + 0x1d8 + (i >> 5) * 4) >> (i & 31)) & 1 else 0
    return 0


def state(): return [dict(list=len(ulist(f)), own=[has(f, c) for c in IDS],
                          bits=[(f.read_u32(SAVE + 0x380 + (c >> 5) * 4) >> (c & 31)) & 1 for c in IDS]) for f in ps]


def take_away(f):
    keep = [c for c in ulist(f) if c not in IDS]
    f.write(LIST, struct.pack("<%dh" % (len(keep) + 1), *keep, -1)); f.write_u32(COUNT, len(keep))
    for c in IDS:
        for base in (0x380, 0x3a0):
            a = SAVE + base + (c >> 5) * 4; f.write_u32(a, f.read_u32(a) & ~(1 << (c & 31)) & 0xffffffff)
        ex = f.read(EXTRA, 133)
        if c in ex:
            i = ex.index(c); a = BONUS + 0x1d8 + (i >> 5) * 4; f.write_u32(a, f.read_u32(a) & ~(1 << (i & 31)) & 0xffffffff)


log("before", state())
take_away(p2 if SIDE == "has" else p1)
log("one side taken away", state())
exec(compile("def lobby(f):" + join, "coop_checks:join", "exec"))
s = state(); log("after join", s)
want = SIDE == "has"
R["own_same"] = s[0]["own"] == s[1]["own"]
R["own_is_host"] = all(bool(v) == want for x in s for v in x["own"])
R["list_same"] = ulist(p1) == ulist(p2)


def tele():
    for f in ps:
        b = f.read_u32(0x25c558)
        for i, (x, z) in enumerate(((23.8, -20.829), (23.5, -20.5))):
            c = b + i * 0xf68; blk = bytearray(f.read(c + 0x6c, 0x48))
            for off in (0x6c, 0x90, 0x9c, 0xa8): blk[off - 0x6c:off - 0x6c + 12] = struct.pack("<3f", x, 0.211, z)
            f.write(c + 0x6c, bytes(blk))


R["aligned"] = synced(tele, "teleport")
if want:
    R["menu_both"] = until(lambda: p1.menu_depth() > 0 and p2.menu_depth() > 0, 20, "menu on both")
    if MISSION and R["menu_both"]:
        time.sleep(1.5); p1.press("cross"); time.sleep(1.5); p2.press("cross")      # both players confirm
        R["mission_both"] = until(lambda: p1.flag() == 1 and p2.flag() == 1, 240, "both in the mission")
        # no memory reads during the 45 s story crawl: a console halted by the debugger for about 1 s leaves 64
        # unacknowledged messages on the other one and the game drops the connection (its own limit)
        t = time.time(); time.sleep(75); log("after the crawl", net())
        R["mission_load_s"] = round(time.time() - t, 1)
        for k, (x, y) in enumerate(((0.7, 0.7), (-0.7, 0.7), (0.7, 0), (0, -0.7), (0.7, 0.7), (0, 0.7))):   # both players play
            p1.stick(x, y); p2.stick(y, x); time.sleep(2.5)
            for f in ps: f.press("square" if k % 2 else "cross", wait=False)
        p1.stick(0, 0); p2.stick(0, 0); time.sleep(1.5)
        a, b = p1.read_u32(0x25c0e4), p2.read_u32(0x25c0e4); time.sleep(3)
        R["mission_runs"] = p1.read_u32(0x25c0e4) > a and p2.read_u32(0x25c0e4) > b
else:
    time.sleep(8); n = net(); log("menu state", n); R["menu_neither"] = all(x["menu"] == 0 for x in n)
if MISSION:      # the pause menu freezes both worlds on one frame
    p1.press("start"); R["paused"] = until(lambda: p1.menu_depth() > 0 and p2.menu_depth() > 0, 15, "paused on both"); time.sleep(2)
    R["pos_same"] = poss(p1) == poss(p2); log("positions", poss(p1), poss(p2))
else:
    R["pos_same"] = synced(lambda: R.__setitem__("pos", poss(p1) == poss(p2)), "compare positions") and R.pop("pos")
R["healthy"] = healthy(); log("net", net())
log("RESULT", SIDE, "PASS" if all(R[k] for k in R if k not in ("unlock_data_equal",)) else "FAIL", R)
