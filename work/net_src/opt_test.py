"""opt_test.py ON1 ON2: set "Co-op Input Delay" via the title Options menu on each client (1 = On, 0 = leave Off),
screenshot the menu, then continue to Load Game.  Clients must be freshly launched (coop.py launch)."""
import os, sys, time
sys.path.insert(0, r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\tools\harness")
from fast import Fast
SH = r"C:\Users\User\Documents\Mod Projects\Lego Star Wars II\work\harness\shots"
want = [int(sys.argv[1]), int(sys.argv[2])]
for n, f in enumerate([Fast.attach(45001), Fast.attach(45002)]):
    for _ in range(30):
        f.wait_frames(60)
        if f.menu_depth() > 0: break
    f.wait_frames(60)
    f.press("cross"); f.wait_frames(90)          # title -> Load dialog
    f.press("circle"); f.wait_frames(90)         # -> New Game / Load Game / Options / Trailers (cursor on Load Game)
    f.press("down"); f.wait_frames(15); f.press("cross"); f.wait_frames(90)    # Options
    f.shot(os.path.join(SH, f"opt_menu_p{n+1}_before.png"), method="window")
    if want[n] and f.read(0x36e88d, 1)[0] == 0:
        f.press("down"); f.wait_frames(30); f.press("cross"); f.wait_frames(30)   # toggle our item
        f.shot(os.path.join(SH, f"opt_menu_p{n+1}_toggled.png"), method="window")
        f.press("down"); f.wait_frames(30); f.press("cross"); f.wait_frames(60)   # Accept
        if f.read(0x36e88d, 1)[0] == 0 and f.menu_depth() > 1:
            f.press("cross"); f.wait_frames(60)
    else:
        f.press("circle"); f.wait_frames(60)
    print(f"P{n+1} option live={f.read(0x36e88d,1)[0]} edit={f.read(0x36ef51,1)[0]} music={f.read(0x36e88a,1)[0]} menu={f.menu_depth()}", flush=True)
    f.shot(os.path.join(SH, f"opt_menu_p{n+1}_after.png"), method="window")
    f.press("up"); f.wait_frames(15)             # back on title menu: cursor to Load Game
    f.press("cross"); f.wait_frames(60)
