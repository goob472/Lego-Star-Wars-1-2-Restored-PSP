r"""Hub -> write next area N (no door, FR not started) -> watch load (alive/area) max 40 s."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
game, N = os.path.abspath(sys.argv[1]), int(sys.argv[2]); sys.argv = sys.argv[:1]
import route as R
f = R.Fast.launch(game=game)
try:
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240); f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=120, poll=0, desc="spawn", fast_after=0)
    f.wait_frames(150)
    for kv in filter(None, os.environ.get('PREPOKE', '').split(',')):
        a, v = kv.split('='); f.write_u32(int(a, 16), int(v, 16)); print('poke', a, v)
    for kv in filter(None, os.environ.get('PRESTR', '').split(',')):
        a, v = kv.split('='); f.write(int(a, 16), v.encode() + bytes(1)); print('str', a, v)
    f.write_u32(R.NEXT_LEVEL, N)
    f.pausing = True; t = time.time(); res = 'timeout'; k = 0
    od = os.path.join(R.ROOT, 'work/diner/test/route/warp_' + os.path.basename(game)); os.makedirs(od, exist_ok=True)
    while time.time() - t < 40:
        if not f.alive(): res = 'EMULATOR CLOSED at %.1f s' % (time.time() - t); break
        try:
            a = R.area(f); pl = f.player()
            if a == N and pl > 0x08800000:
                res = 'loaded area %d at %.1f s' % (a, time.time() - t)
                t2 = time.time()
                while time.time() - t2 < 20 and f.alive(): time.sleep(0.5)
                res += '; 20 s later: ' + ('alive' if f.alive() else 'EMULATOR CLOSED at +%.1f s' % (time.time() - t2))
                try: f.shot(os.path.join(od, 'after.png'), method='window')
                except Exception: pass
                break
        except Exception as e: res = 'debugger lost at %.1f s' % (time.time() - t); time.sleep(1); continue
        if time.time() - t > 3 * k:
            try: f.shot(os.path.join(od, 'w%02d.png' % k), method='window')
            except Exception as e: print('shot', k, e)
            k += 1
        if os.environ.get('SKIPSTART') and k in (4, 6, 8): f.call('input.buttons.press', button='start', duration=6)
        time.sleep(0.5)
    print(os.path.basename(game), 'warp', N, '->', res, flush=True)
finally:
    try: f.kill()
    except Exception: pass
