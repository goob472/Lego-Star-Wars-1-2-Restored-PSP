import sys; sys.path.insert(0,'tools/harness')
from fast import Fast
f=Fast.attach(45001)
for b in sys.argv[2:]:
    f.press(b); f.wait_frames(25)
f.shot("work/harness/shots/_t.png",960,method="internal")
print("prog",f.read_u32(0x36ec50)&0xffff, "mdepth",f.menu_depth())
