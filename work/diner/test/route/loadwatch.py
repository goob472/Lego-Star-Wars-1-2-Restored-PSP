r"""Door -> watch the Mos Eisley A load without screenshots: process alive, pc, ticks, area, every 0.5 s (max 40 s)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game = os.path.abspath(sys.argv[1]); sys.argv = sys.argv[:1]
import route as R
R.out = os.path.join(R.ROOT, 'work/diner/test/route/loadwatch'); os.makedirs(R.out, exist_ok=True)
f = R.Fast.launch(game=game, ini=os.environ.get("LAUNCH_INI", "pfast.ini"))
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150)
    A59 = 0x24c164 + 59 * 0x80 + 0x28; orig59 = f.read(f.va(A59), 4)
    print('area59 level byte before', orig59[0], flush=True)
    door = R.splines.find(os.path.join(R.ROOT, 'work/diner/build/bridge5/map.psc'), 'door_bridge')
    nl = R.walk_across(f, door[0][0], (door[0][2] + door[2][2]) / 2, +1, R.MOS_A, 'door')
    print('door ->', nl, flush=True)
    if os.environ.get('RESTORE59'):
        now = f.read(f.va(A59), 4); f.write(f.va(A59), orig59[:1] + now[1:]); print('area59 byte', now[0], '->', orig59[0], flush=True)
    for kv in filter(None, os.environ.get('POKE', '').split(',')):
        a, v = kv.split('='); f.write_u32(int(a, 16), int(v, 16)); print('poke', a, v, flush=True)
    f.pausing = True; t = time.time(); last = None; k = 0
    while time.time() - t < float(os.environ.get("WATCH", "40")):
        alive = f.alive()
        try:
            st = f.call("cpu.status"); a = R.area(f); pl = f.player()
            row = (alive, hex(st.get('pc', 0)), st.get('stepping'), a, hex(pl))
        except Exception as e:
            row = (alive, 'ERR ' + str(e)[:60])
        if row[2:] != (last or ())[2:] or not alive: print(round(time.time() - t, 1), row, flush=True)
        last = row
        if not alive: break
        if time.time() - t > 2 * k:
            try: f.shot(os.path.join(R.out, 'l%02d.png' % k), method='window')
            except Exception as e: print('shot', k, e)
            k += 1
        time.sleep(0.3)
finally:
    try: f.kill()
    except Exception: pass
