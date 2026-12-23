"""opt_auto_test.py: the title Options menu's "Co-op Input Delay" item toggles Off / Auto (input-stream builds: no fixed
delays), and Accept stores the choice.  One client, freshly launched (coop.py launch with COOP_PLAYERS=1).
`python opt_auto_test.py GAME_DIR` launches it itself.  With SYMS= the build's blob_symbols.txt the item's text is checked too.
Pass/fail from the option bytes (edit copy 0x36ef51 per press, live byte 0x36e88d after Accept)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'harness'))
from fast import Fast
# Accept/Back is the menu's last row; other modules can add rows after Co-op Input Delay (net_delay.c opt_extra_*,
# e.g. Force Sparkles in the LSW1 build), so walk down until the cursor (menu +0x34) is on the last index (+0x12).
MENU_STACK = 0x34aac0                            # 0xe4 bytes per menu; the open menu is entry [menu depth]
def to_last_row(f, wait=30):
    m = MENU_STACK + f.menu_depth() * 0xe4
    last = int.from_bytes(f.read(m + 0x12, 2), "little", signed=True)
    for _ in range(8):
        if f.read_u32(m + 0x34) == last: return
        f.press("down", 6); f.wait_frames(wait)
    if f.read_u32(m + 0x34) != last: raise SystemExit("FAIL: cursor did not reach the last Options row")
if len(sys.argv) > 1:
    os.environ['COOP_PLAYERS'] = '1'
    import coop; coop.launch(os.path.abspath(sys.argv[1]))       # (closed again when this script ends)
SYMS = {l.split()[1]: int(l.split()[0], 16) for l in open(os.environ['SYMS']) if len(l.split()) == 2} if os.environ.get('SYMS') else {}
def label(v): return f.read(SYMS['opt_label'], 40).split(b'\0')[0].decode('latin1') == 'Co-op Input Delay: ' + ('Off' if v == 0x80 else 'Auto') if SYMS else True
f = Fast.attach(45001)
for _ in range(30):
    f.wait_frames(60)
    if f.menu_depth() > 0: break
f.wait_frames(60)
f.press("cross", 6); f.wait_frames(90)       # title -> Load dialog
f.press("circle", 6); f.wait_frames(240)     # -> New Game / Load Game / Options / Trailers (cursor on Load Game)
f.press("down", 6); f.wait_frames(45); f.press("cross", 6); f.wait_frames(90)    # Options (a quicker press is missed)
f.shot(os.path.join(os.environ.get("SHOTS", "."), "opt_menu.png"), method="window", width=640) if os.environ.get("SHOTS") else None
start = f.read(0x36ef51, 1)[0]
f.press("down", 6); f.wait_frames(45)        # our item
seen = []; texts = [label(start)]
for _ in range(5):
    f.press("cross", 6); f.wait_frames(45); seen.append(f.read(0x36ef51, 1)[0]); texts.append(label(seen[-1]))
OFF = 0x80                                    # net_delay.c OPT_OFF; anything else is Auto, also the 0 of a save whose player never chose
want = [1, OFF, 1, OFF, 1] if start == OFF else [OFF, 1, OFF, 1, OFF]
print("start", start, "texts right:", texts, "edit copy after each press:", seen, "expected", want, flush=True)
# leave it on Auto (1), then Accept
for _ in range(2):
    if f.read(0x36ef51, 1)[0] == 1: break
    f.press("cross", 6); f.wait_frames(45)
to_last_row(f, 45); f.press("cross", 6); f.wait_frames(60)    # Accept
live = f.read(0x36e88d, 1)[0]
print("live byte after Accept:", live, flush=True)
print("RESULT", "PASS" if seen == want and live == 1 and all(texts) else "FAIL", flush=True)
