import sys; sys.path.insert(0,'tools/harness')
from fast import Fast
import fast as F
f=Fast.attach(45001)
f.press("cross")
f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=90, poll=0, desc="hub", fast_after=0)
f.wait_frames(150)
print("player",hex(f.player()),"prog",f.read_u32(0x36ec50)&0xffff,"total",f.read_u32(0x25c2e0))
f.shot("work/harness/shots/_t.png",960,method="internal")
