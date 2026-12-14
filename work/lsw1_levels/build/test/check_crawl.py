"""Chapters entered from a Dexter's Diner door open with their text crawl (#21).
LSW2's level start 0x12e338 plays the crawl (0x12e798: the loader 0x127ae8 runs in a thread while the crawl is drawn)
only when, among other tests, the previous level 0x25debc is 28 (the Cantina hub) or the area left has flag 0x40.
New game -> hub -> the Diner (area 59) -> walk into door_to_E1_01 -> Story. Watches the previous level, the current
level, and the crawl flag gp-0x63cc (0x25c49c, set to 1 only on the crawl path, 0x12e8bc) while Negotiations loads.
The fix (lsw1_flow.c lsw1_crawl_test_hook) makes that one read see 28 when the area left is the Diner; the loader
reads the real previous level (checked: after the load it is the Diner's own level number again).
The crawl must also run its length (#58): gp-0x63e4 (0x25c484, 45 s) before it can end; elapsed time 0x25d728.
CASE=pause (#58): a loaded 100% save (tools/testing/make_save100.py, slot 1 of this worker's memory stick), the hub, the
pause menu's "Dexter's Diner" entry (free roam, lsw1_pausediner.c), then Negotiations by its first area as next area (the
same level start; a headless walk into the Diner door stalls in free roam). Free roam is still on at the level start, and
its crawl cut (fr_crawl_hook) made the crawl 0 s long there.
usage: python check_crawl.py   (LT_PORT selects the worker; env FIX=0: A/B with the fix off, lsw1_crawl_hub = 0; env CASE=pause or argument pause)"""
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, os.path.join(ROOT, 'tools', 'harness')); sys.path.insert(0, HERE)
import check_level_end as C
import play
lt = C.lt
PREV_LEVEL, CUR_LEVEL, CRAWL, CUR_AREA, NEXT = 0x25debc, 0x25c444, 0x25c49c, 0x25c4a0, 0x25c420
man = json.load(open(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'manifest.json')))
NEG = next(l for l in man['levels'] if l['code'] == 'e1_01')
s32 = lambda f, a: struct.unpack('<i', f.read(a, 4))[0]
ok = True


def check(name, cond, extra=''):
    global ok
    ok &= bool(cond); print('%-56s %s %s' % (name, 'ok' if cond else 'FAIL', extra), flush=True)


FIX = os.environ.get('FIX', '1') == '1'
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
CASE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('CASE', 'door')
if CASE == 'pause':
    import subprocess
    SD = os.path.join(ROOT, 'work', 'testgame', '_memstick', os.environ.get('LT_PORT', '45011'), 'PSP', 'SAVEDATA')
    os.makedirs(SD, exist_ok=True)
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'testing', 'make_save100.py'), SD, '--slot', '1', '--force'],
                   check=True, stdout=subprocess.DEVNULL)
    lt.stage_newgame = lt.stage_loadgame              # the title menu's Load, slot 1
f = C.start()
if not FIX: f.write_u32(S['lsw1_crawl_hub'], 0); print('A/B: fix off', flush=True)
area = lambda: f.read_u32(f.read_u32(CUR_AREA) + 0x11c) if f.read_u32(CUR_AREA) else -1
if CASE == 'pause':                                   # pause menu -> Dexter's Diner, as a player goes
    f.press('start'); f.wait_frames(50)
    for _ in range(min(f.read_u32(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross')
else: f.write_u32(NEXT, 59)
for k in range(300):
    if area() == 59 and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000: break
    f.wait_frames(20)
f.wait_frames(60)
diner_level = s32(f, CUR_LEVEL)
check('in the Diner', area() == 59, 'area %d level %d prev %d' % (area(), s32(f, CUR_LEVEL), s32(f, PREV_LEVEL)))
def door_menu():
  a = f.read_u32(CUR_AREA); arr, n = f.read_u32(a + 0x1c0), f.read_u32(a + 0x1c4)
  door = next((struct.unpack_from('<3f', f.read(arr + 0xa0 * k + 0x64, 12)) for k in range(n)
               if f.read(arr + 0xa0 * k, 32).split(b'\0')[0].lower() == b'door_to_e1_01'), None)
  check('door_to_E1_01 found', door is not None)
  if door is None: print('RESULT FAIL', flush=True); __import__('killmine').killmine(); sys.exit(1)
  bot = play.Bot(f)
  MENU = 0x25cfac                                        # GAMEA2_hub_menu_flag: 1 once the door hook opened the chapter menu
  f.write_u32(MENU, 0)
  menu = lambda: f.read_u32(MENU) == 1 or area() != 59 or f.read_u32(NEXT) != 0xffffffff
  for k in range(4):                                     # walk in from 0.8 short in short steps; a stop just short: again, further
      f.teleport(door[0], door[1] + 0.05, door[2] - 0.8, hold=0.3); f.wait_frames(20)
      for j in range(8):
          if menu(): break
          bot.steer(door[0], door[2] + 0.15 * k, tol=0.12, frames=30)
      f.stick(0, 0)
      if menu(): break
  print('  door', [round(v, 2) for v in door], 'P1', [round(v, 2) for v in (bot.pos() or ())], flush=True)
  check('the door opened the chapter menu', menu(), 'attempts %d' % (k + 1))
  for k in range(8):                                     # Story: the chapter menu's first entry
      if area() != 59 or f.read_u32(NEXT) != 0xffffffff: break
      f.wait_frames(60); f.press('cross')
if CASE == 'pause': f.write_u32(NEXT, NEG['areas'][0])
else: door_menu()
seen = []; crawl = 0; length = 0.0
for k in range(3000):
    st = (s32(f, PREV_LEVEL), s32(f, CUR_LEVEL), f.read_u32(CRAWL))
    if not seen or seen[-1] != st: seen.append(st)
    crawl |= st[2] == 1
    if st[2] == 1: length = max(length, struct.unpack('<f', f.read(0x25d728, 4))[0])
    if area() in NEG['areas'] and f.read_u32(NEXT) == 0xffffffff and f.player() > 0x08800000: break
    f.wait_frames(2)
print('  (previous level, level, crawl flag) as they changed:', seen, flush=True)
check('Story loads a Negotiations area', area() in NEG['areas'], 'area %d' % area())
check('the crawl played (crawl flag 1 while loading)' if FIX else 'A/B: no crawl with the fix off', crawl == FIX)
if FIX: check('the crawl ran its length (45 s, no button pressed)', length >= 40.0, '%.1f s' % length)
during = sorted({x[0] for x in seen if x[2] == 1}) or [s32(f, PREV_LEVEL)]     # what the loader reads, while it loads
check('the loader saw the real previous level (the Diner\'s)', during == [diner_level],
      'previous level %s while loading, Diner %d' % (during, diner_level))
print('RESULT', 'PASS' if ok else 'FAIL', flush=True)
__import__('killmine').killmine()
