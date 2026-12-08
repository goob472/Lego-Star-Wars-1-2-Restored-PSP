r"""Rigid check: Dexter (id 240) and WA-7 (id 241) are loaded and spawned in Dexter's Diner.

Reads game state through the PPSSPP debugger (no screenshots):
  charsys = *0x0025bec8; model slot of id = u16 charsys+0x1c table [id] (0xffff = no model loaded)  (notes/D3.md)
  character objects: stride 0xf68, s16 char id at +0xf22, position f32 x3 at +0x6c; the pool is scanned around the
  player's own object (+-96 objects).
PASS = both ids have a model slot and at least one live object each.
usage: tools\venv\Scripts\python.exe work\lsw1_levels\tools\check_diner_npcs.py
"""
import os, struct, sys, time
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'test'))
import lt
from fast import Fast

IDS = {240: 'Dexter', 241: 'WA-7'}
STRIDE, OFF_ID, OFF_POS = 0xf68, 0xf22, 0x6c


def sym(name):
    for ln in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')):
        p = ln.split()
        if len(p) >= 2 and p[1] == name: return int(p[0], 16)
    raise SystemExit('no symbol ' + name)


os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1'); time.sleep(2)
f = Fast.launch(game=lt.GAME, exe=lt.EXE, ini=os.path.join(lt.HERE, 'ptest.ini')); lt.attach = lambda: f
FR = sym('fr_active')
lt.stage_newgame()
for attempt in range(2):
    lt.stage_todiner(); f.wait_frames(180)
    if lt.area(f) == lt.DINER and f.read_u32(FR) == 1: break
    f.write_u32(lt.NEXT_LEVEL, lt.HUB); lt.wait_area(f, lt.HUB, 120, presses_max=0)
if not (lt.area(f) == lt.DINER and f.read_u32(FR) == 1):
    print('RESULT: PRECONDITION FAILED (not in the Diner)'); sys.exit(2)

cs = f.read_u32(0x0025bec8)
count = f.read_u32(cs)
t = f.read_u32(cs + 0x1c)
tab = t if 0x08800000 <= t < 0x0c000000 else cs + 0x1c          # pointer to the table, or the table inline
slots = {i: struct.unpack('<H', f.read(tab + 2 * i, 2))[0] for i in IDS}
p0 = f.read_u32(0x002498dc)
found = {i: [] for i in IDS}
for k in range(-96, 97):
    o = p0 + k * STRIDE
    if not (0x08800000 <= o < 0x0c000000): continue
    cid = struct.unpack('<h', f.read(o + OFF_ID, 2))[0]
    if cid in IDS:
        found[cid].append((hex(o), [round(v, 2) for v in struct.unpack('<3f', f.read(o + OFF_POS, 12))]))
ok = all(slots[i] != 0xffff for i in IDS) and all(found[i] for i in IDS)
lt.note('diner NPCs', ok, charsys=hex(cs), char_count=count, slot_table=hex(tab),
        model_slots={IDS[i]: slots[i] for i in IDS}, objects={IDS[i]: found[i] for i in IDS})
os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
print('RESULT:', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)
