r"""Night Mos Eisley A (make_night_area.py): New Game -> Cantina -> walkway door -> Mos Eisley A (FR), then
  * data checks: area 20's path is the FR copy, level pool free space, frame rate over 10 s (normal speed);
  * window captures of the emulator window from the OS (not the emulator's own screenshot) at a few spots.
usage: python night_shot.py <game folder> <out dir>"""
import ctypes, ctypes.wintypes as W, json, os, struct, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
import route                                         # its helpers; main() only runs as a script
from route import Fast, area, pos, walk_across, wait_area, splines, ROOT, NEXT_LEVEL, HUB, MOS_A
from PIL import Image

game, out = os.path.abspath(sys.argv[1]), sys.argv[2]
os.makedirs(out, exist_ok=True)
u32 = ctypes.windll.user32; g32 = ctypes.windll.gdi32


def window_of(pid):
    found = []
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def cb(h, _):
        p = W.DWORD(); u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u32.IsWindowVisible(h): found.append(h)
        return True
    u32.EnumWindows(cb, 0)
    return found[0] if found else None


def capture(pid, path):
    """PrintWindow (PW_RENDERFULLCONTENT) of the emulator's window: what the OS shows, the game area included."""
    h = window_of(pid); r = W.RECT(); u32.GetClientRect(h, ctypes.byref(r)); w, hgt = r.right, r.bottom
    dc = u32.GetDC(h); mdc = g32.CreateCompatibleDC(dc); bmp = g32.CreateCompatibleBitmap(dc, w, hgt)
    g32.SelectObject(mdc, bmp); u32.PrintWindow(h, mdc, 3)
    class BIH(ctypes.Structure):
        _fields_ = [('biSize', W.DWORD), ('biWidth', W.LONG), ('biHeight', W.LONG), ('biPlanes', W.WORD),
                    ('biBitCount', W.WORD), ('biCompression', W.DWORD), ('biSizeImage', W.DWORD),
                    ('biXPelsPerMeter', W.LONG), ('biYPelsPerMeter', W.LONG), ('biClrUsed', W.DWORD), ('biClrImportant', W.DWORD)]
    bi = BIH(ctypes.sizeof(BIH), w, -hgt, 1, 32, 0, 0, 0, 0, 0, 0); buf = ctypes.create_string_buffer(w * hgt * 4)
    g32.GetDIBits(mdc, bmp, 0, hgt, buf, ctypes.byref(bi), 0)
    Image.frombuffer('RGB', (w, hgt), buf, 'raw', 'BGRX', 0, 1).save(path)
    g32.DeleteObject(bmp); g32.DeleteDC(mdc); u32.ReleaseDC(h, dc)
    return path


def note(step, ok, **kw):
    kw.update(step=step, ok=ok); print(json.dumps(kw), flush=True)


f = Fast.launch(game=game)
try:
    u32.ShowWindow(window_of(f.pid), 3)              # maximised: a large capture
    f.wait_frames(1000, timeout=90); f.press("cross"); f.wait_frames(240)
    f.press("up"); f.wait_frames(15); f.press("cross")
    f.wait_until(lambda: (f.press("cross", wait=False), f.wait_frames(45), f.player() > 0x08800000)[2], timeout=180,
                 poll=0, desc="spawn", fast_after=0)
    f.wait_frames(200)
    note('new game -> hub', area(f) == HUB, area=area(f))
    door = splines.find(os.path.join(ROOT, 'work/diner/build/bridge5/map.psc'), 'door_bridge')
    dx = door[0][0]; dz = (door[0][2] + door[2][2]) / 2
    route.shot = lambda f, name: None
    nl = 0xffffffff                                   # walk east over the door: try each stick direction from x - 0.4
    for sx, sy in ((1, 0), (0, 1), (0, -1), (-1, 0), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
        f.teleport(dx - 0.4, 0.05, dz, hold=0.4); f.wait_frames(20)
        f.stick(sx, sy); t = time.time()
        while time.time() - t < 1.5 and nl == 0xffffffff: f.wait_frames(4); nl = f.read_u32(NEXT_LEVEL)
        f.stick(0, 0)
        note('walk', nl != 0xffffffff, stick=(sx, sy), pos=pos(f), next=nl)
        if nl != 0xffffffff: break
    ok = wait_area(f, MOS_A, 150)
    syms = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work/inject/out_lsw1_night/blob_symbols.txt')) if len(l.split()) == 2}
    tab = syms['lsw1_area_table'] + 8                 # the LSW1 build's area table (GAME_area_table = lsw1_area_table + 8)
    ap = f.read_u32(tab + 20 * 0x80); apath = f.read(ap, 48).split(bytes(1))[0].decode('latin-1')
    note('Mos Eisley A (FR)', ok and 'MosEisley_FR' in apath, area=area(f), path=apath, pos=pos(f))
    pool = [f.read_u32(a) for a in (0x25c0a4, 0x25c0a8, 0x25bf74)]
    note('level pool', True, free_kb=(pool[1] - pool[0]) // 1024, size_kb=pool[2] // 1024)
    f.wait_frames(120)
    dts = []; t0 = time.time()                         # the game's own frame time (float dt 0x25de28), sampled 10 s
    hints = set()                                      # tips shown meanwhile (active hint record 0x25c6fc, +0 s16 text id)
    while time.time() - t0 < 20:
        dts.append(f.read_f32(0x25de28)); h = f.read_u32(0x25c6fc)
        if 0x08800000 <= h < 0x0a000000: hints.add(int.from_bytes(f.read(h, 2), "little"))
        time.sleep(0.05)
    note('no tag tip (602) in the FR spaceport', 602 not in hints, tips_seen=sorted(hints))
    if 'lsw1_nv_skipped' in syms:                      # parked-vehicle updates skipped / run (lsw1_d3.c), after the 20 s
        note('parked vehicle updates', True, skipped=f.read_u32(syms['lsw1_nv_skipped']), run=f.read_u32(syms['lsw1_nv_run']))
    note('frame time (20 s, standing)', True, avg_fps=round(len(dts) / sum(dts), 1), worst_fps=round(1 / max(dts), 1))
    capture(f.pid, os.path.join(out, 'night_a_1_arrival.png'))
    if os.environ.get('PROFILE'):                      # statistical profile: pause, read pc/ra, resume (PROFILE samples)
        smp = []; f.pausing = True
        for _ in range(int(os.environ['PROFILE'])):
            f._send('cpu.stepping', {}); t = time.time()
            while not f.call('cpu.status').get('stepping') and time.time() - t < 2: pass
            r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
            try: st = f.read(g['sp'], 768) if 0x08800000 <= g['sp'] < 0x09fff000 else bytes(768)
            except Exception: st = bytes(768)
            smp.append((g['pc'] - 0x08804000, g['ra'] - 0x08804000,
                        [w - 0x08804000 for w in struct.unpack('<192I', st) if 0x08804000 <= w < 0x08c80000]))
            f._send('cpu.resume', {}); time.sleep(0.004 + 0.011 * (len(smp) % 3) / 2)
        f.pausing = False
        json.dump(smp, open(os.path.join(out, 'prof.json'), 'w')); note('profile', True, samples=len(smp))
    # walk around; meanwhile record every tip the game asks for (fr_hint_hook entry: regs[4] = the tip's text id)
    bp = syms['fr_hint_hook'] + 0x08804000; seen = []
    f.pausing = True; f.call('cpu.breakpoint.add', address=bp, enabled=True); f.ws.settimeout(0.2)
    def pump(sec):
        t = time.time()
        while time.time() - t < sec:
            try: m = json.loads(f.ws.recv())
            except Exception: continue
            if m.get('event') != 'cpu.stepping': continue
            r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
            seen.append(f.read_u32(g['a0'] + 4 * 4) & 0xffff); f._send('cpu.resume', {})
    shots = []
    for k, (sx, sy) in enumerate(((0, 1), (1, 0), (0, -1))):
        f.stick(sx, sy); pump(2.5); f.stick(0, 0); pump(0.7); shots.append(k)
    f.call('cpu.breakpoint.remove', address=bp); f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    h = f.read_u32(0x25c6fc)
    note('tips asked for while walking, none shown', not (0x08800000 <= h < 0x0a000000), asked=sorted(set(seen)),
         calls=len(seen), tip_now=int.from_bytes(f.read(h, 2), "little") if 0x08800000 <= h < 0x0a000000 else None)
    for k, (sx, sy) in enumerate(((0, 1), (1, 0), (0, -1))):
        f.stick(sx, sy); time.sleep(2.5); f.stick(0, 0); f.wait_frames(40)
        capture(f.pid, os.path.join(out, 'night_a_%d.png' % (k + 2)))
    note('captures', True, out=out)
except Exception as e:
    note('error', False, err=repr(e)[:300])
finally:
    __import__('killmine').killmine()
