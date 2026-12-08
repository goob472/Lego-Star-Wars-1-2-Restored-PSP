"""crowd_watch.py [ports...] [secs=N] [noload] : attach to running client(s), get to the hub from the title/save screen
(unless noload), then every ~2 s print per client: streamer pending/last, characters loaded in the db, pool free,
and the character ids present in the room. Used to verify the restored PS2 Cantina crowd (bh_crowd.c)."""
import sys, time
sys.path.insert(0, r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\tools\harness")
from fast import Fast

args = [a for a in sys.argv[1:]]
secs = 90
for a in list(args):
    if a.startswith("secs="): secs = int(a[5:]); args.remove(a)
noload = "noload" in args
ports = [int(a) for a in args if a.isdigit()] or [45001]
cl = [Fast.attach(p) for p in ports]

def u16s(f, addr, n):
    out = []
    for i in range(0, n * 2, 4):
        v = f.read_u32(addr + i); out += [v & 0xffff, v >> 16]
    return out[:n]

def s32(v): return v - (1 << 32) if v & 0x80000000 else v

def snap(f):
    db = f.read_u32(0x25bec8)
    mp = f.read_u32(db + 0x1c) if db else 0
    loaded = [i for i, v in enumerate(u16s(f, mp, 0xf0)) if v != 0xffff] if mp else []
    base = f.read_u32(0x25c558); cnt = f.read_u32(0x25de9c)
    present = [f.read_u32(base + i * 0xf68 + 0xf20) >> 16 for i in range(min(cnt, 64))] if base else []
    free = f.read_u32(0x25c0a8) - f.read_u32(0x25c0a4)
    return dict(pend=s32(f.read_u32(0x25c1a0)), last=s32(f.read_u32(0x25c1a4)), area=f.read_u32(f.read_u32(0x25c4a0) + 0x11c) if f.read_u32(0x25c4a0) else None,
                loaded=loaded, present=present, free_kb=free // 1024, size_kb=f.read_u32(0x25bf74) // 1024)

if not noload:
    for f in cl:
        for _ in range(60):
            if f.player(): break
            f.press("cross", 6); f.wait_frames(60)
t0 = time.time()
while time.time() - t0 < secs:
    for n, f in enumerate(cl):
        s = snap(f)
        print("P%d t=%3d area=%s pend=%d last=%d free=%dK/%dK loaded(%d)=%s present(%d)=%s" % (
            n + 1, time.time() - t0, hex(s["area"]) if s["area"] is not None else None, s["pend"], s["last"], s["free_kb"], s["size_kb"],
            len(s["loaded"]), s["loaded"], len(s["present"]), sorted(s["present"])), flush=True)
    time.sleep(2)
