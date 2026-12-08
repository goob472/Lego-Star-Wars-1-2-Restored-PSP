"""coop_flow.py [nocoop] : both clients (already launched by coop.py launch) -> load save -> hub -> co-op connect
(unless nocoop) -> report crowd, unlock/load status of Han(28)/Greedo(165), sitter state; P1 then enters the BH room."""
import sys, time; sys.path.insert(0, r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\tools\harness")
from fast import Fast
SY = r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\inject\out_bh\blob_symbols.txt"
syms = {l.split()[1]: int(l.split()[0], 16) for l in open(SY) if len(l.split()) == 2}
ps = [Fast.attach(45001), Fast.attach(45002)]
def chars(f):
    base = f.read_u32(0x25c558); cnt = f.read_u32(0x25de9c)
    return [f.read_u32(base + i * 0xf68 + 0xf20) >> 16 for i in range(cnt)] if base else []
def status(f, tag):
    db = f.read_u32(0x25bec8); mp = f.read_u32(db + 0x1c) if db else 0
    def loaded(i):
        if not mp: return None
        a = mp + i * 2; v = f.read_u32(a & ~3); return ((v >> 16) if a & 2 else v) & 0xffff
    print(tag, "chars", chars(f), "unlocked28/165", f.call("memory.read_u32", address=0)["value"] if False else "",
          "loaded28/165", loaded(28), loaded(165), "spawned", f.read_u32(syms["spawned"]), "menu", f.menu_depth(), flush=True)
for i, f in enumerate(ps):
    for step in range(40):
        if f.player(): break
        f.press("cross", 6); f.wait_frames(60)
p1, p2 = ps; p1.wait_frames(240)
status(p1, "P1 single")
if "nocoop" not in sys.argv:
    def lobby(f):
        f.press("start", 6); f.wait_frames(30)
        for _ in range(3): f.press("down", 6); f.wait_frames(8)
        f.press("cross", 6); f.wait_frames(90)
    lobby(p1); p1.press("cross", 6); p1.wait_frames(180)
    lobby(p2); p2.wait_frames(120); p2.press("down", 6); p2.wait_frames(10); p2.press("cross", 6); p2.wait_frames(600)
    status(p1, "P1 coop"); status(p2, "P2 coop")
p1.teleport(23.2, 0.211, -20.829, hold=0.6); p1.wait_frames(600)
status(p1, "P1 in room")
