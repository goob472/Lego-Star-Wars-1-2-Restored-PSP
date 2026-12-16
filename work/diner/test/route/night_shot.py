r"""Night Mos Eisley A (make_night_area.py): New Game -> Cantina -> walkway door -> Mos Eisley A (FR), then
  * data checks: area 20's path is the FR copy, level pool free space, frame rate over 10 s (normal speed);
  * window captures of the emulator window from the OS (not the emulator's own screenshot) at a few spots.
usage: python night_shot.py <game folder> <out dir>
  AREA=21: then on to that FR area (the game's next-area global, as route.py does for area D), checks and captures there.
  The census lists the people of the area: character type, AI script and the script's current state (their AI block
  holds pointers to both names), so the crowd's scripts and the absence of enemy scripts are checked from memory."""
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
    hub_start = pos(f)
    syms = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work/inject/out_lsw1_night/blob_symbols.txt')) if len(l.split()) == 2}
    def cstr(a, n=24):
        if not 0x08800000 <= a < 0x0c000000: return None
        b = f.read(a, n).split(bytes(1))[0]
        return b.decode() if 2 <= len(b) < n and all(32 < c < 127 for c in b) else None
    def scr_name(a):
        """a script's name: the first name the script record holds (inline or by pointer)"""
        if not 0x08800000 <= a < 0x0c000000: return None
        for o in range(0, 0x40, 4):
            t = cstr(a + o) or cstr(f.read_u32(a + o))
            if t: return '%s@%x' % (t, o)
        return hex(a)
    def census():
        """AI characters in use: (type, [names the AI block points at: script, state, ...], x, z)"""
        base, n = f.read_u32(0x25c558), f.read_u32(0x25de9c); out = []
        for i in range(min(n, 64)):
            c = base + i * 0xf68; blk = f.read(c, 0xf68)
            if not struct.unpack_from('<I', blk, 0x20c)[0] & 1 or struct.unpack_from('<b', blk, 0x290)[0] != -1: continue
            cid = struct.unpack_from('<h', blk, 0xf22)[0]
            ty = cstr(f.read_u32(syms['lsw1_chars_table'] + cid * 0x48 + 0xc)) if 0 <= cid < 400 else None
            ai = c + 0x2b8                            # AI block: +4 script, +8 current state (state +0x18 name; 0xcbc24)
            scr, st = struct.unpack_from('<II', blk, 0x2b8 + 4)
            names = [scr_name(scr), cstr(f.read_u32(st + 0x18)) if 0x08800000 <= st < 0x0c000000 else None]
            if os.environ.get('AIDUMP'): names.append(' '.join('%x' % w for w in struct.unpack_from('<12I', blk, 0x2b8)))
            names.insert(0, scr_name(struct.unpack_from('<I', blk, 0x2b8)[0]))   # +0: the script running now (a referenced one)
            out.append((ty, names, round(struct.unpack_from('<f', blk, 0x6c)[0], 1), round(struct.unpack_from('<f', blk, 0x74)[0], 1), c, cid))
        return out
    if os.environ.get('HUB_CENSUS'):                  # the Cantina crowd's states, a few times a minute apart
        for k in range(int(os.environ.get('HUB_CENSUS'))):
            note('hub census', True, people=[(p[0], p[1][2], p[2], p[3]) for p in census()]); f.wait_frames(600)
        raise SystemExit
    if os.environ.get('HUB_LOOK'):                   # the bridge, its fences and the parked speeder: captures, and
        def speeder():                               # the speeder's place over time from memory
            sp = [p for p in census() if p[0] and 'speeder' in p[0].lower()]
            return (sp[0][2], sp[0][3]) if sp else None
        f.wait_frames(300); s0 = speeder(); note('hub speeder', s0 is not None, pos=s0)
        for k, (x, z, sx, sy) in enumerate(((65.4, -1.65, 0, -1), (65.6, -0.2, 0, -1), (66.0, 0.9, 0, -1))):
            f.teleport(x, 0.05, z, hold=0.4); f.wait_frames(20)
            f.stick(sx, sy); f.wait_frames(4); f.stick(0, 0); f.wait_frames(60)
            capture(f.pid, os.path.join(out, 'hub_look_%d.png' % k))
        f.wait_frames(600); s1 = speeder()
        moved = None if not (s0 and s1) else round(((s1[0] - s0[0]) ** 2 + (s1[1] - s0[1]) ** 2) ** 0.5, 3)
        note('hub speeder still parked after 10 s and players beside it', moved is not None and moved < 0.05, pos=s1, moved=moved)
        f.teleport(67.0, 0.05, -1.65, hold=0.4); f.wait_frames(20); f.stick(0, -1)
        half = False; nl = 0xffffffff; t = time.time()
        while time.time() - t < 6 and nl == 0xffffffff:
            f.wait_frames(2); nl = f.read_u32(NEXT_LEVEL); x = pos(f)[0]
            if not half and x > 69.0: half = True; capture(f.pid, os.path.join(out, 'hub_look_bridge.png'))
        f.stick(0, 0)
        note('door halfway along the bridge', nl != 0xffffffff, pos=pos(f), next=nl)
        raise SystemExit
    if os.environ.get('UNLOCK_ALL'):                  # every character unlocked before Mos Eisley loads: LSW2's two
        for k in range(16): f.write_u32(0x36ec00 + 4 * k, 0xffffffff)          # bitfields 0x36ec00/20 and LSW1's own
        for k in range(16): f.write(syms['lsw1_save_unl'] + k, b'\xff')       # (lsw1_save.c)
    door = splines.find(os.path.join(ROOT, 'work/diner/build/bridge7/map_final.psc'), 'door_bridge')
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
    if os.environ.get('BRIDGE_LOAD'):                 # the bridge's load: the track playing (0x242d06; 0 = Titles) and
        t0 = time.time(); k = 0                         # the screen's colour, until Mos Eisley A has run a while
        while time.time() - t0 < 25:
            tr = struct.unpack('<h', f.read(0x242d06, 2))[0]
            pth = os.path.join(out, 'bridge_load_%02d.png' % k); capture(f.pid, pth)
            im = Image.open(pth); w_, h_ = im.size; px = list(im.crop((w_ // 4, h_ // 4, 3 * w_ // 4, 3 * h_ // 4)).resize((32, 18)).getdata())
            rgb = [round(sum(p_[i] for p_ in px) / len(px), 1) for i in range(3)]
            print(json.dumps({'t': round(time.time() - t0, 2), 'track': tr, 'area': area(f), 'rgb': rgb}), flush=True)
            k += 1; f.wait_frames(10)
        raise SystemExit
    ok = wait_area(f, MOS_A, 150)
    AREA = int(os.environ.get('AREA', MOS_A))
    if ok and AREA != MOS_A:
        f.wait_frames(300); f.write_u32(NEXT_LEVEL, AREA); ok = wait_area(f, AREA, 150)
    syms0 = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work/inject/out_lsw1_night/blob_symbols.txt')) if len(l.split()) == 2}
    tab = syms['lsw1_area_table'] + 8                 # the LSW1 build's area table (GAME_area_table = lsw1_area_table + 8)
    ap = f.read_u32(tab + AREA * 0x80); apath = f.read(ap, 48).split(bytes(1))[0].decode('latin-1')
    tag = 'abcde'[AREA - MOS_A]
    note('Mos Eisley %s (FR)' % tag.upper(), ok and area(f) == AREA and 'MosEisley_FR' in apath, area=area(f), path=apath, pos=pos(f))
    if os.environ.get('STAND'):                       # measure standing here (x,z) instead of at the arrival
        sx_, sz_ = (float(v) for v in os.environ['STAND'].split(',')); f.teleport(sx_, pos(f)[1] + 0.05, sz_, hold=0.5); f.wait_frames(60)
    if os.environ.get('CROWD_TAG'):                   # unlocked LSW1 / LSW2 characters in the crowd, and tagging one
        BASE = {'moseisleycitizen', 'cantinaaliens', 'jawa', 'sandtrooper', 'barman', 'cantinaband', None}
        if AREA == 23: f.teleport(121.0, -0.486, -18.9, hold=0.4)   # the hangar (its own crowd group)
        mine = {}
        for k in range(20):
            f.wait_frames(60)
            for p in census():
                if p[0] not in BASE and p[0] and any(n and n.lower().startswith('frcrowd') for n in p[1][:2]):
                    mine[p[0]] = p
        lsw1 = sorted(k_ for k_, p in mine.items() if p[5] >= 240); lsw2 = sorted(k_ for k_, p in mine.items() if p[5] < 240)
        note('unlocked characters in the crowd', bool(mine), loaded=f.read_u32(syms0['lsw1_fr_crowd_loaded']), lsw1=lsw1, lsw2=lsw2)
        pl = f.read_u32(0x2498dc); id0 = struct.unpack('<h', f.read(pl + 0xf22, 2))[0]; got = None
        for p in census():                            # the ones here now, each tried once
            if p[0] in BASE or not any(n and n.lower().startswith('frcrowd') for n in p[1][:2]): continue
            for dx, dz in ((0.4, 0), (-0.4, 0), (0, 0.4), (0, -0.4)):   # from each side: the target must be in front
                x, y, z = struct.unpack('<3f', f.read(p[4] + 0x6c, 12))
                f.teleport(x + dx, y + 0.05, z + dz, hold=0.1); f.wait_frames(2)
                f.press('triangle'); f.wait_frames(45)
                pl = f.read_u32(0x2498dc); idn = struct.unpack('<h', f.read(pl + 0xf22, 2))[0]
                if idn != id0: break
            print(json.dumps({'tag flag': hex(f.read_u32(p[4] + 0x20c) & 0x1000)}), flush=True)
            print(json.dumps({'try': p[0], 'id': p[5], 'now': idn}), flush=True)
            if idn != id0: got = (p[0], idn); break
        note('tag a crowd member', got is not None, was=id0, now=got)
        raise SystemExit
    if os.environ.get('DINER_BACK'):                  # Diner -> its pause entry "Mos Eisley Cantina": the hub's own start
        f.write_u32(NEXT_LEVEL, 59); ok = wait_area(f, 59, 150); f.wait_frames(300)
        note('Diner', ok and area(f) == 59, area=area(f))
        f.write_u32(NEXT_LEVEL, HUB); ok = wait_area(f, HUB, 150); f.wait_frames(120); p_ = pos(f)
        near = abs(p_[0] - hub_start[0]) < 1.5 and abs(p_[2] - hub_start[2]) < 1.5
        note('Cantina from the Diner, at the hub start', ok and area(f) == HUB and near, pos=p_, hub_start=hub_start,
             prev_level=struct.unpack('<i', f.read(0x25debc, 4))[0])
        raise SystemExit
    if os.environ.get('NO_RATS'):                    # area B: no womp rats (they fought the players: the action track)
        rats = 0; kinds = set()
        f.teleport(28.5, 0.01, 0.5, hold=0.4)       # by the cantina-side gate, where the sentry droids stood
        for k in range(10):
            f.wait_frames(120)
            for p in census():
                kinds.add(p[0]); rats += bool(p[0] and ('womp' in p[0].lower() or 'sentry' in p[0].lower()))
        note('no womp rats or sentry droids in 20 s', rats == 0, rats=rats, kinds=sorted(k for k in kinds if k))
        raise SystemExit
    if os.environ.get('EXIT_C'):                     # area D: the hangar's way back to area C (door_exit_c, x 113.25)
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
            f.teleport(114.6, -0.486, -15.5, hold=0.4); f.wait_frames(20)
            f.stick(sx, sy); t = time.time(); nl = 0xffffffff
            while time.time() - t < 3 and nl == 0xffffffff: f.wait_frames(4); nl = f.read_u32(NEXT_LEVEL)
            f.stick(0, 0); p_ = pos(f)
            note('to area C, stick %s' % ((sx, sy),), nl == 22, next=nl, pos=p_)
            if nl != 0xffffffff:                     # arrives where D's own door to C does (C's door_d_to_c points 5..8)
                ok = wait_area(f, 22, 150); f.wait_frames(30); p_ = pos(f)
                note('area C after the hangar exit, at the door from D', ok and area(f) == 22 and -5.6 < p_[0] < -4.7 and 0.4 < p_[2] < 0.9,
                     area=area(f), pos=p_)
                raise SystemExit
        raise SystemExit
    if os.environ.get('FALCON_IN8'):                 # from the hangar floor outside the Falcon: each stick direction for 3 s
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
            f.teleport(122.9, -0.486, -14.6, hold=0.4); f.wait_frames(20)
            f.stick(sx, sy); t = time.time(); nl = 0xffffffff; path = []
            while time.time() - t < 3 and nl == 0xffffffff: f.wait_frames(6); nl = f.read_u32(NEXT_LEVEL); path.append(pos(f))
            f.stick(0, 0)
            note('from outside, stick %s' % ((sx, sy),), nl != 0xffffffff, next=nl,
                 path=[(round(q[0], 2), round(q[2], 2)) for q in path[::4]] + [(round(path[-1][0], 2), round(path[-1][2], 2))])
            if nl != 0xffffffff: raise SystemExit
        raise SystemExit
    if os.environ.get('FALCON_WALK'):                # out of the Falcon through door_finish_in (the macOS session's route.py walk)
        # FALCON_WALK=in: from the hangar floor outside into the ship (as a player comes); else out of the ship
        sx0, sz0, tx, tz = {'in': (122.9, -14.6, 120.863, -13.682),         # FALCON_WALK=hangar: from the hangar floor
                            'hangar': (119.6, -13.75, 121.39, -13.8)}.get(os.environ['FALCON_WALK'], (120.863, -13.682, 121.74, -14.08))
        f.wait_frames(60); f.teleport(sx0, -0.486, sz0, hold=0.4); f.wait_frames(60); best = None
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
            f.teleport(sx0, -0.486, sz0, hold=0.2); f.wait_frames(10)
            x0, _, z0 = pos(f); f.stick(sx, sy); f.wait_frames(6); f.stick(0, 0); f.wait_frames(4); x1, _, z1 = pos(f)
            gain = ((tx - x0) ** 2 + (tz - z0) ** 2) ** 0.5 - ((tx - x1) ** 2 + (tz - z1) ** 2) ** 0.5
            if best is None or gain > best[0]: best = (gain, sx, sy)
        f.teleport(sx0, -0.486, sz0, hold=0.3); f.wait_frames(10)
        f.stick(best[1], best[2]); t = time.time(); nl = 0xffffffff
        while time.time() - t < 5 and nl == 0xffffffff: f.wait_frames(4); nl = f.read_u32(NEXT_LEVEL)
        f.stick(0, 0); px, py, pz = pos(f)
        base, n = f.read_u32(0x25c558), f.read_u32(0x25de9c); near = []
        for i in range(n):
            cc = base + i * 0xf68
            if not f.read_u32(cc + 0x20c) & 1: continue
            x, y, z = struct.unpack('<3f', f.read(cc + 0x6c, 12))
            if ((x - px) ** 2 + (z - pz) ** 2) ** 0.5 < 1.2:
                near.append((i, struct.unpack('<h', f.read(cc + 0xf22, 2))[0], struct.unpack('<b', f.read(cc + 0x290, 1))[0], round(x, 2), round(y, 2), round(z, 2)))
        note('out of the Falcon through its door', nl != 0xffffffff, stick=best[1:], pos=(px, py, pz), next=nl, near=near)
        raise SystemExit
    if os.environ.get('RAMP_WATCH'):                 # who stands at the Falcon's door (door_finish_in, x 121.2..121.4, z -14)
        f.teleport(117.0, 0.3, -14.5, hold=0.5)
        seen = {}
        for k in range(15):
            f.wait_frames(120)
            for p in census():
                dd = ((p[2] - 121.45) ** 2 + (p[3] + 14.0) ** 2) ** 0.5
                if dd < 1.5: seen.setdefault((p[0], p[1][1] if len(p[1]) > 1 else None), []).append((k * 2, p[2], p[3]))
        note('characters within 1.5 of the Falcon door in 30 s', not seen, near=[(str(k), v[:4], len(v)) for k, v in seen.items()])
        raise SystemExit
    if os.environ.get('HANGAR_STATES'):             # area D: who is in the hangar and what state each is in
        def pstates():
            base = f.read_u32(0x25c558); out = []
            for i in range(2):
                c = base + i * 0xf68; st = f.read_u32(c + 0x2b8 + 8)
                out.append(cstr(f.read_u32(st + 0x18)) if 0x08800000 <= st < 0x0c000000 else None)
            return out
        f.teleport(114.6, -0.486, -15.5, hold=0.4)
        seen = {}
        for k in range(12):
            f.wait_frames(60)
            for p in census():
                if p[2] < 105: continue
                key = (p[0], tuple(n for n in p[1][:3]))
                seen.setdefault(key, []).append((p[2], p[3]))
            base = f.read_u32(0x25c558)
            fx = [[f.read_u32(base + i * 0xf68 + 0x378), hex(f.read_u32(base + i * 0xf68 + 0x368)),
                   round(struct.unpack('<f', f.read(base + i * 0xf68 + 0x36c, 4))[0], 2)] for i in range(2)]
            tg = []
            for i in range(2):
                e = f.read_u32(base + i * 0xf68 + 0x368)
                if 0x08800000 <= e < 0x0c000000:
                    cid = struct.unpack('<h', f.read(e + 0xf22, 2))[0]
                    tg.append(cstr(f.read_u32(syms['lsw1_chars_table'] + cid * 0x48 + 0xc)) if 0 <= cid < 400 else cid)
            mu = [struct.unpack('<i', f.read(a_, 4))[0] for a_ in (0x25e214, 0x25e218, 0x25c9e4, 0x25d7a4)]
            print(json.dumps({'t': k, 'party': pstates(), 'fight': fx, 'targets': tg, 'music is/want/other/pair': mu,
                              'pos': pos(f)}), flush=True)
            if k == 4: f.teleport(120.0, -0.486, -16.5, hold=0.4)
            if k == 8: f.teleport(121.0, -0.486, -18.9, hold=0.4)
        for k_, v in sorted(seen.items(), key=str): print(json.dumps({'who': k_, 'n': len(v), 'at': v[-1]}), flush=True)
        raise SystemExit
    if os.environ.get('HANGAR_RESPAWN'):             # area D: the hangar's crowd (frcrowd2) comes back after the
        def crowd(scr):                              # player knocks it out, while the player is in the hangar
            return [p for p in census() if any(n and n.lower().startswith(scr + '@') for n in p[1][:2])]
        def hp(c): return f.read(c + 0xf35, 1)[0]                        # hit points (lsw1_cmds2.c C_HP)
        def xyz(c): return struct.unpack('<3f', f.read(c + 0x6c, 12))
        f.teleport(121.0, 0.3, -18.9, hold=0.5); f.wait_frames(240)
        h0 = [p for p in crowd('frcrowd2') if hp(p[4]) > 0]
        note('hangar crowd with the player in the hangar', len(h0) >= 2, hangar=[(p[0], p[2], p[3]) for p in h0], player=pos(f))
        knocked = 0
        for p in h0:                                 # walk into each one and attack (Square) until it falls
            c = p[4]
            for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if hp(c) == 0 or not f.read_u32(c + 0x20c) & 1: break
                x, y, z = xyz(c); f.teleport(x - 0.35 * sx, y + 0.05, z + 0.35 * sy, hold=0.2)
                f.stick(sx * 0.3, -sy * 0.3); f.wait_frames(3); f.stick(0, 0)
                for _ in range(4): f.press('square', frames=4, gap=10)
            knocked += hp(c) == 0 or not f.read_u32(c + 0x20c) & 1
        note('hangar crowd knocked out by the player', knocked >= 1, knocked=knocked, of=len(h0))
        f.teleport(121.0, 0.3, -18.9, hold=0.5)
        for t in (3, 6, 10, 15, 20):
            f.wait_frames(180 if t <= 6 else 240 if t == 10 else 300)
            back = [p for p in crowd('frcrowd2') if hp(p[4]) > 0]
            note('hangar crowd %d s later' % t, len(back) >= 1, alive=len(back), who=[(p[0], p[2], p[3]) for p in back], player=pos(f))
        capture(f.pid, os.path.join(out, 'hangar_respawn.png'))
        raise SystemExit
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
    cen = census()
    note('census', True, people=[p[:4] for p in cen])
    if os.environ.get('UNLOCK_ALL'):                  # the player's characters in the crowd (type=RandomMap, frcrowd)
        loc = ('moseisleycitizen', 'cantinaaliens', 'sandtrooper', 'jawa')
        mine = [(p[0], p[5]) for p in cen if p[1][1] and p[1][1].startswith('frcrowd') and p[0].lower() not in loc]
        note('unlocked characters in the crowd (name, id)', len(mine) >= 2 and any(i >= 242 for _, i in mine)
             and any(i < 240 for _, i in mine), chars=mine, loaded=f.read_u32(syms['lsw1_fr_crowd_loaded']))
    note('no enemy scripts, crowd on the Cantina script', not [p for p in cen if p[1][1] and p[1][1].split('@')[0].lower() in
         ('storm', 'stormreinforce', 'stormgate', 'stormthief', 'takeover', 'atsttrooper', 'missiontrooper', 'spy',
          'hangarattack', 'patrol', 'spawnattack', 'thief', 'sniper')] and all(p[1][1] and p[1][1].startswith('frcrowd') for p in cen
         if p[0] in ('moseisleycitizen', 'cantinaaliens', 'sandtrooper')) and any(p[0] == 'sandtrooper' for p in cen))
    if os.environ.get('BRAWL'):                       # hit a sandtrooper of the crowd: the Cantina's brawl must start
        import math
        tr = [p for p in cen if p[0] == 'sandtrooper'][0][4]
        BRAWL_STATES = ('TakenHitFromPlayer', 'FightBack', 'EnterBrawl', 'GeneralEnterBrawl', 'NeutralEnterBrawl', 'Brawl', 'Restart')
        def tpos(): return f.read_f32(tr + 0x6c), f.read_f32(tr + 0x70), f.read_f32(tr + 0x74)
        # one real blow (player 1's sword swing, hit kind 0x4c) through the engine's damage call: lsw1_flow.c test hook
        ar = f.read_u32(0x25c4a0)
        note('area behaves as the Cantina (+0x12ec)', f.read_u32(ar + 0x12ec) == 176, area=f.read_u32(ar + 0x11c), acts_as=f.read_u32(ar + 0x12ec))
        p1 = f.read_u32(0x2498dc); f.write_u32(syms['lsw1_test_hit_kind'], 0x4c)
        def blow(victim):
            """one blow of player 1 on victim; for 4 s: the damage calls (attacker -> victim) and the state changes asked
            for (0x137694 entry, 0xcbc24 entry: AI block - 0x2b8 = the character)"""
            ev = []
            f.pausing = True
            for b in (0x137694, 0xcbc24): f.call('cpu.breakpoint.add', address=b + 0x08804000, enabled=True)
            time.sleep(0.3); f.write_u32(syms['lsw1_test_hit_by'], p1); f.write_u32(syms['lsw1_test_hit'], victim)
            t1 = time.time(); f.ws.settimeout(0.5)
            while time.time() - t1 < 4 and len(ev) < 80:
                try: m = json.loads(f.ws.recv())
                except Exception: continue
                if m.get('event') != 'cpu.stepping': continue
                r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
                if m['pc'] - 0x08804000 == 0xcbc24: ev.append(('state', g['a0'] - 0x2b8, cstr(g['a1'], 32)))
                else: ev.append(('hit', g['a0'], g['a1']))
                f._send('cpu.resume', {})
            for b in (0x137694, 0xcbc24): f.call('cpu.breakpoint.remove', address=b + 0x08804000)
            time.sleep(0.2); f._send('cpu.resume', {}); f.ws.settimeout(10); f.pausing = False
            return ev
        # the Cantina's brawl takes in the crowd within 4 units of the one hit (SetStateArea "range=4"): hit the
        # sandtrooper with most crowd around it (another sandtrooper's reaction is still checked as the first one's)
        def near(c):
            cx, cz = f.read_f32(c + 0x6c), f.read_f32(c + 0x74)
            return sum(1 for q in census() if q[1][1] and q[1][1].startswith('frcrowd') and q[4] != c
                       and (q[2] - cx) ** 2 + (q[3] - cz) ** 2 < 3.5 ** 2)
        for _ in range(20):
            cen = census(); trs = [p[4] for p in cen if p[0] == 'sandtrooper']
            tr = max(trs, key=near); n_near = near(tr)
            if n_near: break
            f.wait_frames(60)
        x, y, z = tpos(); f.teleport(x + 0.6, y + 0.05, z, hold=0.3); f.wait_frames(20)
        ev = blow(tr)
        reacted = ('state', tr, 'TakenHitFromPlayer') in ev
        crowd_blows = [(a, v) for k, a, v in ev if k == 'hit' and a not in (p1, 0)]
        f.wait_frames(15); capture(f.pid, os.path.join(out, 'night_%s_brawl.png' % tag))
        names = {p[4]: p[0] for p in cen}; names[p1] = 'player 1'
        note('hit sandtrooper -> Cantina brawl', reacted and len(crowd_blows) > 0, crowd_near=n_near, trooper_state=[s_ for k, c_, s_ in ev if k == 'state' and c_ == tr],
             crowd_blows=[(names.get(a, '%x' % a), names.get(v, '%x' % v)) for a, v in crowd_blows][:12])
        f.wait_frames(60 * 20)                         # brawl over (Timer -15..-10 s): back to walking about
        after = census()
        note('after the brawl: crowd back to walking about, nobody fighting the player', not [p for p in after if p[1][2] in BRAWL_STATES],
             states=sorted(set((p[0], p[1][2]) for p in after if p[1][1] and p[1][1].startswith('frcrowd'))))
    capture(f.pid, os.path.join(out, 'night_%s_1_arrival.png' % tag))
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
    f.call('cpu.breakpoint.remove', address=bp); pump(0.5)          # a hit already queued: resume it
    f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    h = f.read_u32(0x25c6fc)
    note('tips asked for while walking, none shown', not (0x08800000 <= h < 0x0a000000), asked=sorted(set(seen)),
         calls=len(seen), tip_now=int.from_bytes(f.read(h, 2), "little") if 0x08800000 <= h < 0x0a000000 else None)
    for k, (sx, sy) in enumerate(((0, 1), (1, 0), (0, -1))):
        f.stick(sx, sy); time.sleep(2.5); f.stick(0, 0); f.wait_frames(40)
        capture(f.pid, os.path.join(out, 'night_%s_%d.png' % (tag, k + 2)))
    note('captures', True, out=out)
except SystemExit: pass
except Exception as e:
    note('error', False, err=repr(e)[:300])
finally:
    __import__('killmine').killmine()
