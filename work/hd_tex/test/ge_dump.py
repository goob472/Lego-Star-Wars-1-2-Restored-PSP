"""ge_dump.py GAME_DIR TAG : Cantina, then PPSSPP websocket gpu.record.dump -> TAG.ppdmp (GE frame dump)."""
import os, sys, base64, time
sys.path.insert(0, os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'tools', 'harness'))
from fast import Fast
HERE = os.path.dirname(os.path.abspath(__file__))
game, tag = sys.argv[1], sys.argv[2]
f = Fast.launch(game=game, port=45021, ini=os.path.join(HERE, "phd.ini"))
try:
    f.wait_frames(1000, timeout=90); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2],
                 timeout=120, poll=0, desc="hub spawn", fast_after=0)
    f.wait_frames(900)
    r = f.call("gpu.record.dump")
    uri = r.get("uri", "")
    print({k: (v if k != "uri" else v[:60]) for k, v in r.items()})
    data = base64.b64decode(uri.split(",", 1)[1])
    open(os.path.join(HERE, tag + ".ppdmp"), "wb").write(data); print("bytes", len(data))
finally:
    f.kill()
