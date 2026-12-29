"""Night version of a Mos Eisley area for the free-roam (FR) route (proof of concept: area A).

usage: python make_night_area.py <extracted area dir> <out root> [--level-dir episode_iv/moseisley_fr] [--hub <map\\map\\ai dir>]
  (area C: the input is make_fr_data.py's copy of it, so --hub names the extracted Cantina ai folder)
  in : <area dir>/<name>.psc .rtl .txt ... (e.g. levels/episode_iv/moseisley/moseisley_a)
  out: <out root>/levels/<level dir>/<name>/... (every file of the area, night ones changed) and
       <out root>/pairs_night_<name>.txt  (archive path = file, for add_files.py)

What changes (the real Mos Eisley level is untouched: fr_mode.c points the area at this copy only while FR is on):
  * <name>.psc DISP: every baked vertex colour (GE 8888, ABGR) is multiplied by NIGHT_TINT (alpha kept).
    Meshes without vertex colours are lit by the engine with the area's lights (.rtl).
  * <name>.rtl: each light record's two colour triples (+0x18, +0x24; 0x8c-byte records after the u32 version)
    are multiplied by LIGHT_TINT (ambient and directional lights become a dim blue moonlight).
  * <name>.txt settings block: background gradient (backr/g/b_top, _bottom, _x) set to a night sky, and the
    commented-out fog lines replaced by a dark blue distance fog.
Per-area dressing (DRESS, area A so far; areas are done one at a time):
  * lamps: warm light baked into the night colours around each (x, y, z, radius): lit doorways and plazas. Only the
    pieces drawn once are lit, at their place in the world (their world matrix); a piece drawn at several places
    shares one set of colours and stays unlit.
  * crowd, the Cantina's (2026-12-15): ai/level.scp keeps the area's own start-up state (doors, locator
    groups) and is otherwise replaced: no enemies, only a crowd. Citizens, cantina aliens, jawas and sandtroopers all
    run the Cantina crowd's own script (levels/map/map/ai/party.scp, copied as ai/frcrowd.scp with MapCombat /
    MapJedi / MapNonJedi): they walk between the area's TALK locators and leave by a SPAWN one, and a hit from a
    player starts a brawl around the one hit (TakenHitFromPlayer -> EnterBrawl), as in the Cantina. Set 2 keeps
    `crowd` of the others alive (now and then an alien instead of a citizen), set 3 `troopers` sandtroopers.
    The changes to the Cantina script: the main bar's locator groups become TALK / SPAWN, and the crowd is made
    neutral (SetSide "neutral" where the Cantina has "default"; in the Cantina that is already neutral, a
    sandtrooper's default side is the enemy's). The creatures placed in the .ai2 with an enemy script are removed,
    those with the citizen script get the crowd script; enemies spawned by the level scripts left as they are
    (area B's AT-ST pilot, the mission mode's troopers) are stopped by fr_mode.c FR3 (fr_spawn_gate).
  * creatures: extra .ai2 creature records (parked vehicles, droids) copied from a template record of the area,
    with a new name, position, yaw and the nav node of the nearest locator. Their models must be loaded with the
    level (FR keeps Mos Eisley's own level file, so the FR level .txt in the archive is never read).
  * blowups: blow-ups destroyed as the area starts (script TriggerBlowUp "name=x", engine 0x1c5b30; they break
    apart visibly, debris and studs: area B's barricades are removed by fr_mode.c instead).
  * no_splines: splines renamed in the .psc so the game no longer finds them (bonus_zone_N: a Double Score Zone).
  * lamps='auto': one lamp on each TALK / SPAWN locator (where people gather and come in), none closer than 3 units
    to another.
"""
import math, os, re, shutil, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'LSW1-PSP', 'tools'))
from nu20 import chunks
import disp

NIGHT_TINT = (0.34, 0.40, 0.62)          # baked colours: R, G, B multipliers
LIGHT_TINT = (0.38, 0.45, 0.70)          # engine lights
SKY = dict(backr_top=6, backg_top=10, backb_top=34, backr_bottom=0, backg_bottom=0, backb_bottom=4,
           backr_x=2, backg_x=6, backb_x=22)
FOG = dict(fognear=10, fogfar=48, fogr=8, fogg=12, fogb=30, foga=255)
WARM = (1.0, 0.70, 0.36)                 # lamp light colour (x the day colour)
LAMP_GAIN = 0.95

DRESS = {
    'moseisley_a': dict(
        lamps=[(-6.14, 0.0, -0.89, 2.4), (-3.96, 0.0, -3.71, 2.2), (5.19, 0.0, -12.93, 2.4), (3.6, 0.0, -15.3, 2.6),
               (3.0, 0.0, -11.1, 2.2), (-2.9, 0.0, -0.4, 2.2), (0.4, 0.0, -8.2, 2.6), (-0.4, 0.0, -12.2, 2.2),
               (6.9, 0.0, -15.9, 2.4)],
        # 16 people alive, or 11 with 5 more creatures, drop the area to 30 fps; so does one dewback, or a
        # podracer with a second extra vehicle (vehicles cost more per frame than people).
        crowd=8, troopers=2,
        start=[('MosEisleyCitizen', 3), ('cantinaaliens', 2), ('jawa', 1)],
        # name, template record, character, x, z, yaw (u16 angle)
        creatures=[('FR_Gonk_4', 'GonkDroid_1', 'GonkDroid', 1.57, -4.0, 0x0000)]),
    'moseisley_b': dict(
        lamps='auto',
        # (its two scrap barricades: removed by fr_mode.c from the first frame, no debris; blowups= here showed them
        # breaking apart for a few seconds)
        crowd=8, troopers=2,
        start=[('MosEisleyCitizen', 3), ('cantinaaliens', 2), ('jawa', 1)],
        # (no parked landspeeder on the used lot: its jawa buys any landspeeder that enters, the one driven in from
        # area A included, which is the game's own feature; a parked one would be sold as soon as it was boarded)
        creatures=[],
        no_splines=['bonus_zone_1'],      # the used lot's Double Score Zone (the game finds it by this name)
        # 2026-12-16: area A's music, and no womp rats: level3.scp kept three alive in the alley (set 4, RatSpawn)
        # and they attacked, so the game played the action track (audio/music.txt quiactpair)
        music='qui_mos_a', idle_scripts=['level3'],
        # 2026-12-16: its three placed sentry droids (script "Chatting", which B does not have, so the game's default:
        # they shoot at the players by the cantina-side gate, so the action track played there every time) are removed
        drop=['sentrydroid_1', 'sentrydroid_2', 'sentrydroid_3']),
    # the Cantina itself (input: make_fr_data.py's copy, without the midtro): indoors, so a lighter night (the
    # doorway shows the night sky) with warm pools at the tables; its only locators are WALK, no way in or out, so
    # the crowd wanders between them and never leaves (top-ups appear out of view, as in its own script)
    'moseisley_c': dict(
        tint=(0.62, 0.62, 0.80), light_tint=(0.70, 0.70, 0.88),
        lamps='auto', lamp_groups=('WALK',),
        talk='Walk', spawn=None,
        crowd=8, troopers=2,
        start=[('cantinaaliens', 3), ('MosEisleyCitizen', 2), ('jawa', 1)],
        creatures=[],
        # area D's way back from the hangar (door_exit_c) arrives where D's own door to C does (2026-12-16)
        arrival_door=dict(name='door_exit_c', level='MosEisley_c', like='door_d_to_c')),
    # the Falcon's street and hangar (reached from C straight into the hangar, fr_mode.c FR11). Without the spy's
    # chase and the hangar fight (its scripts are enemy scripts); the big gate in the street still opens when a
    # player reaches it, as the free-roam copy already had it (state OpenGate)
    'moseisley_d': dict(
        tint=(0.62, 0.62, 0.80), light_tint=(0.70, 0.70, 0.88),
        lamps='auto', lamp_groups=('MISSIONTALK', 'PATROL', 'HANGAR', 'OUTOFWAY'),
        talk='MissionTalk', spawn=None,
        music='qui_moscant2',     # the whole area (street and hangar) plays area C's track (2026-12-16)
        # a way back to area C at the hangar's entrance (2026-12-16); a short name: 15 bytes free in D's name table
        exit_door=dict(name='door_exit_c', level='MosEisley_c', x=113.25, z=-15.54, y=-0.486, half=1.0),
        crowd=8, troopers=2,
        start=[('MosEisleyCitizen', 3), ('cantinaaliens', 2), ('jawa', 1)],
        keep_states=['OpenGate'],
        # the hangar, where the players arrive from C: a crowd of its own that stays there (its floor's spawn points)
        room2=dict(talk='HSpawnRight', trigger='Hangar', crowd=3, start=[('MosEisleyCitizen', 1), ('cantinaaliens', 1)]),
        update_extra=['if IsVisible "big_gate_pop3" == 1 and', 'if EitherPlayerInTriggerArea "SpyCut" == 1 goto OpenGate',
                      'if IsVisible "big_gate_pop3" == 1 and', 'if EitherPlayerInTriggerArea "SpyCut2" == 1 goto OpenGate'],
        creatures=[]),
}
CROWD2 = 'frcrowd2'  # the crowd script of a second room (room2: its own locator group)
TROOPER = 'SandTrooper'
CROWD = 'frcrowd'
BRAWL_RANGE = 10                                             # units around the one hit (the Cantina's is 4)
CROWD_COMBAT = ('MapCombat', 'MapJedi', 'MapNonJedi')        # scripts the Cantina crowd's brawl refers to (Source=Local)
ENEMY_SCRIPTS = {'storm', 'stormreinforce', 'stormgate', 'stormthief', 'takeover', 'atsttrooper', 'missiontrooper',
                 'spy', 'hangarattack', 'patrol', 'spawnattack', 'thief', 'sniper'}   # = fr_mode.c fr_enemy_scripts


COL_BITS = {4: (5, 6, 5, 0), 5: (5, 5, 5, 1), 6: (4, 4, 4, 4), 7: (8, 8, 8, 8)}   # GE colour formats: R, G, B, A bits


def col_rgb(col, cf):
    """GE vertex colour -> 0..255 R, G, B"""
    out = []; sh = 0
    for bits in COL_BITS[cf][:3]:
        v = col >> sh & ((1 << bits) - 1); out.append(v * 255 // ((1 << bits) - 1)); sh += bits
    return tuple(out)


def col_pack(col, cf, *rgb):
    """R, G, B (0..255) into the GE colour `col` (its alpha kept)"""
    out = 0; sh = 0
    for bits, v in zip(COL_BITS[cf][:3], rgb):
        out |= (v * ((1 << bits) - 1) + 127) // 255 << sh; sh += bits
    return out | (col & ~((1 << sh) - 1) & (0xffffffff if cf == 7 else 0xffff))


POS_SCALE = {'b': 128.0, 'h': 32768.0, 'f': 1.0}            # GE positions: s8 / s16 are normalised


def mesh_matrices(d):
    """mesh origin -> [world matrix (12 floats: X, Y, Z axes, translation) of each place it is drawn]"""
    def f24(x): return struct.unpack('<f', struct.pack('<I', (x & 0xffffff) << 8))[0]
    out = {}; cur = None
    for r in disp.records(d):
        if r['type'] == 0x83 and r['tgt']:
            cur = None
            for k in range(8):
                if struct.unpack_from('<I', d, r['tgt'] + 4 * k)[0] >> 24 == 0x3a:          # WORLDMATRIXNUMBER, 12 x DATA
                    cur = [f24(struct.unpack_from('<I', d, r['tgt'] + 4 * (k + 1 + i))[0]) for i in range(12)]; break
        elif r['type'] == 0x82: out.setdefault(r['tgt'], []).append(cur); cur = None
    return out


def night_psc(b, lamps=()):
    c, _ = chunks(b); cm = {t: (p, s) for t, p, s in c}
    dp, ds = cm['DISP']; d = bytearray(b[dp:dp + ds])
    done = set(); nv = 0; nl = 0; mesh_world = {}; mats = mesh_matrices(bytes(d))
    for m in disp.mesh_origins(bytes(d)):
        j = m + 4; vt = None; va = None
        while True:
            x = struct.unpack_from('<I', d, j)[0]; j += 4; cmd = x >> 24; a = x & 0xffffff
            if cmd == 0x12: vt = a
            elif cmd == 0x01: va = m + ((a - (1 << 24)) if a & 0x800000 else a)
            elif cmd == 0x04:
                n = a & 0xffff
                if vt is None or va is None: raise SystemExit('PRIM before VTYPE/VADDR in mesh %#x' % m)
                if vt >> 11 & 3: raise SystemExit('indexed draw in mesh %#x (not handled)' % m)
                size, F = disp.vlayout(vt)
                if m not in mesh_world:
                    # lamps light the pieces drawn once (world matrix: render list record 0x83 before the mesh's
                    # 0x82); a piece drawn at several places shares its colours, so it is left unlit
                    w = mats.get(m, ())
                    mesh_world[m] = w[0] if len(w) == 1 else None
                M = mesh_world[m]
                if 'c' in F:
                    off, fmt, _ = F['c']
                    cf = (vt >> 2) & 7
                    for k in range(n):
                        p = va + k * size + off
                        if p in done: continue
                        done.add(p); col = struct.unpack_from('<' + fmt, d, p)[0]
                        day = col_rgb(col, cf)
                        lit = 0.0
                        if M and lamps and 'p' in F:
                            po, pf, _ = F['p']
                            q3 = [v / POS_SCALE[pf] for v in struct.unpack_from('<3' + pf, d, va + k * size + po)]
                            x, y, z = (q3[0] * M[i] + q3[1] * M[3 + i] + q3[2] * M[6 + i] + M[9 + i] for i in range(3))
                            for lx, ly, lz, lr in lamps:
                                dx, dy, dz = x - lx, (y - ly) * 0.6, z - lz; q = math.sqrt(dx * dx + dy * dy + dz * dz)
                                if q < lr: lit = max(lit, (1 - q / lr) * (1 - q / lr))
                            nl += lit > 0
                        r, g, bl = (min(255, int(c * t + c * w * LAMP_GAIN * lit))
                                    for c, t, w in zip(day, NIGHT_TINT, WARM))
                        struct.pack_into('<' + fmt, d, p, col_pack(col, cf, r, g, bl)); nv += 1
                va += n * size
            elif cmd == 0x0b: break
    print('  psc: %d vertex colours tinted, %d lit by %d lamps' % (nv, nl, len(lamps)))
    return b[:dp] + bytes(d) + b[dp + ds:]


def no_splines(b, names):
    """rename splines (same length, 'X' for their 7th letter) in the name table: the game looks them up by name"""
    for n in names:
        old = n.encode() + b'\0'
        if b.count(old) != 1: raise SystemExit('psc: spline %s found %d times' % (n, b.count(old)))
        new = n[:6] + 'X' + n[7:]
        b = b.replace(old, new.encode() + b'\0'); print('  psc: spline %s -> %s' % (n, new))
    return b


def night_rtl(b):
    d = bytearray(b); n = (len(d) - 4) // 0x8c; k = 0
    for i in range(n):
        r = 4 + i * 0x8c
        for o in (0x18, 0x24):
            v = struct.unpack_from('<3f', d, r + o)
            if any(v):
                struct.pack_into('<3f', d, r + o, *(x * t for x, t in zip(v, LIGHT_TINT))); k += 1
    print('  rtl: %d light colours tinted' % k)
    return bytes(d)


def night_txt(t, music=None):
    """music: one track for the whole area (music= and music_other=, e.g. area D's street and hangar)"""
    if music:
        t, k = re.subn(r'(?m)^(music(?:_other)?)="[^"]*"', r'\g<1>="%s"' % music, t)
        if k < 1: raise SystemExit('txt: no music line')
        print('  txt: music %s (%d line%s)' % (music, k, 's' if k > 1 else ''))
    a = t.index('settings_start'); e = t.index('settings_end', a); s = t[a:e]
    for key, v in SKY.items():
        s, k = re.subn(r'(?m)^(\s*)%s=\S+' % key, r'\g<1>%s=%d' % (key, v), s)
        if k == 0:      # area D: commented out (//backr_x=0): set it
            s, k = re.subn(r'(?m)^(\s*)//\s*%s=\S+' % key, r'\g<1>%s=%d' % (key, v), s)
        if k != 1: raise SystemExit('txt: %s: %d matches' % (key, k))
    s = re.sub(r'(?m)^//\s*fog\w*=\S*\r?\n', '', s)
    nl = '\r\n' if '\r\n' in t else '\n'
    s = s.rstrip() + nl + ''.join('\t%s=%s%s' % (k, v, nl) for k, v in FOG.items())
    print('  txt: night sky gradient, fog %s' % FOG)
    return t[:a] + s + t[e:]


MINIKIT = 4     # .cns pickup type of a minikit canister (A 3, B 3, C 1, D 2: the counts the areas' own headers give)


def no_minikits(b):
    """.cns (pickups: u32 1, u32 n, n x {u8 type, f32 x y z, s16 id (-1, or the id an obstacle reveals), u8 flags}):
    the minikit canisters out (2026-12-16: free roam's spaceport is not the chapter, whose minikits the save keeps)"""
    v, n = struct.unpack_from('<2I', b, 0)
    if v != 1 or 8 + 16 * n != len(b): raise SystemExit('cns: not version 1 with 16-byte records')
    keep = [b[8 + 16 * i:24 + 16 * i] for i in range(n) if b[8 + 16 * i] != MINIKIT]
    print('  cns: %d minikit(s) out, %d pickups left' % (n - len(keep), len(keep)))
    return struct.pack('<2I', 1, len(keep)) + b''.join(keep)


def no_minikit_cuts(t):
    """the obstacles that reveal a minikit (hack=32+pickup id) play a camera cut onto it: no cut (nothing to show)"""
    nl = '\r\n' if '\r\n' in t else '\n'; out = []; n = 0
    for blk in re.split(r'(?=obstacle_start)', t):
        m = re.search(r'(?m)^\s*hack=(\d+)', blk)
        if blk.startswith('obstacle_start') and m and 32 < int(m.group(1)) < 64:
            e = blk.index('obstacle_end')
            head = re.sub(r'(?m)^[ \t]*(camera_spline|cam_start_time|cam_end_time|cam_blend_in_time|cam_blend_out_time|hack)=[^\r\n]*\r?\n', '', blk[:e])
            blk = head + blk[e:]; n += 1
        out.append(blk)
    if n: print('  txt: %d minikit reveal cut(s) out' % n)
    return ''.join(out)


def add_exit_door(psc, txt, door):
    """A door of its own (2026-12-16: a way from the Falcon's hangar back to area C at the hangar's entrance).
    door: name, level, x, z, y (floor), half (half width along z), the plane across x; it fires walking toward -x
    (1_way: LSW2 fires one when the player goes from the plane normal's negative side to its positive side, BOOT
    0x12debc; this order has the normal toward -x). The .txt entry follows the area's own door to the same level, so
    an arrival from that level still uses the original door's arrival points."""
    x, z, y, h = door['x'], door['z'], door['y'], door['half']
    lo, hi = y - 0.02, y + 1.2
    plane = [(x, lo, z - h), (x, hi, z - h), (x, hi, z + h), (x, lo, z + h)]
    arrive = [(x + 1.0, y, z - 0.25), (x + 1.0, y, z + 0.25), (x + 1.5, y, z - 0.25), (x + 1.5, y, z + 0.25)]   # hangar side
    return add_door_spline(psc, txt, door, plane + arrive, 'door_d_to_c')


def add_door_spline(psc, txt, door, pts, after, flags=0xc):
    """Append a door spline (4 plane points, 4 arrival points) to the .psc and its door entry to the .txt, after the
    entry of spline `after`."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import add_bridge, nu20
    name = door['name'].encode()
    c, _ = nu20.chunks(psc); ch = {t: (p, s) for t, p, s in c}
    np_, ns = ch['NTBL']; nlen = struct.unpack_from('<I', psc, np_ + 8)[0]
    if b'\0' + name + b'\0' in b'\0' + psc[np_ + 12:np_ + 12 + nlen]: raise SystemExit('psc already has %s' % door['name'])
    if 12 + nlen + len(name) + 1 > ns: raise SystemExit('NTBL padding too small for %s' % door['name'])
    b = bytearray(psc); b[np_ + 12 + nlen:np_ + 12 + nlen + len(name) + 1] = name + b'\0'
    struct.pack_into('<I', b, np_ + 8, nlen + len(name) + 1)
    sp, _ = ch['SST0']; cnt, dsz = struct.unpack_from('<II', b, sp + 8)
    rec = struct.pack('<HHI', len(pts), flags, nlen) + b''.join(struct.pack('<3f', *q) for q in pts)
    body = bytes(b[sp + 16:sp + 16 + dsz]) + rec
    size = 16 + len(body); size += (-size) % 16
    sst = b'SST0' + struct.pack('<III', size, cnt + 1, len(body)) + body; sst += bytes(size - len(sst))
    out = add_bridge.fix_disp_cross(nu20.replace_chunk(bytes(b), 'SST0', sst), ch['DISP'][0])
    nl = '\r\n' if '\r\n' in txt else '\n'
    after = 'spline="%s"' % after
    k = txt.index(after); k = txt.index('door_end', k) + len('door_end')
    txt = txt[:k] + '%sdoor_start%s\tspline="%s"%s\tlevel="%s"%s\t1_way%sdoor_end' % (
        nl, nl, door['name'], nl, door['level'], nl, nl) + txt[k:]
    print('  door %s -> %s, plane %s' % (door['name'], door['level'], [tuple(round(v, 2) for v in q) for q in pts[:4]]))
    return out, txt


def add_arrival_door(psc, txt, door):
    """The far end of another area's added door (2026-12-16: area C's end of area D's door_exit_c). The game sets the
    players down at the arrival points of the spline with the same name as the door they came through; without one
    they start at the area's start. A copy of door['like'] (that area's own door from the same place: the same
    arrival points), its plane sunk 50 below the floor so it never fires."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools', 'harness'))
    import splines
    like = [(n, fl, p) for n, fl, p in splines.splines(psc) if n == door['like']]
    if len(like) != 1: raise SystemExit('psc: %s found %d times' % (door['like'], len(like)))
    _, fl, pts = like[0]
    pts = [(x, y - 50.0, z) for x, y, z in pts[:4]] + list(pts[4:])
    return add_door_spline(psc, txt, door, pts, door['like'], fl)


def sub1(t, old, new, what):
    if t.count(old) != 1: raise SystemExit('%s: %r found %d times' % (what, old, t.count(old)))
    return t.replace(old, new)


def fr_crowd_scp(party, talk='Talk', spawn='Spawn'):
    """The Cantina crowd's script (levels/map/map/ai/party.scp) for a free-roam Mos Eisley area. spawn=None: an area
    without entrances, where the crowd never leaves (ChooseNextLocator always picks another place to stand)."""
    nl = '\r\n' if '\r\n' in party else '\n'
    t = party
    t = sub1(t, 'GetLocatorFromGroup "name=MainBar" "random"', 'GetLocatorFromGroup "name=%s" "random"' % talk, 'party.scp')
    t = sub1(t, 'GetLocatorFromGroup "name=MainRoomSpawn"', 'GetLocatorFromGroup "name=%s"' % (spawn or talk), 'party.scp')
    if not spawn: t = sub1(t, 'if Random < 0.75 goto GetIdleLocator', 'if AlwaysTrue == 1 goto GetIdleLocator', 'party.scp')
    # the Cantina picks the room by its "Area" message; a free-roam area has one room, played as the main bar
    t = sub1(t, 'if Message "Area" == 0 goto MainRoom_GetIdleLocator', 'if AlwaysTrue == 1 goto MainRoom_GetIdleLocator', 'party.scp')
    t = sub1(t, 'if Message "Area" == 0 goto MainRoom_GetExitLocator', 'if AlwaysTrue == 1 goto MainRoom_GetExitLocator', 'party.scp')
    t = sub1(t, 'SetSide "default"', 'SetSide "neutral"', 'party.scp')
    # the brawl takes in the crowd within BRAWL_RANGE of the one hit (the Cantina: 4, for its small room; the streets
    # are wider and the crowd spread out, so more of it joins in; 2026-12-15)
    t = sub1(t, 'SetStateArea "range=4"', 'SetStateArea "range=%g"' % BRAWL_RANGE, 'party.scp')
    t = sub1(t, 'SetOpponent "reset"%s\t\tCanOpenDoors' % nl, 'SetOpponent "reset"%s\t\tSetSide "neutral"%s\t\tCanOpenDoors' % (nl, nl),
             'party.scp Base')
    head = ("// Free-roam Mos Eisley crowd (make_night_area.py): the Cantina crowd's script (map\\ai\\party.scp) with the"
            " main bar's%s// locator groups as Talk / Spawn and the side neutral (a sandtrooper's default side is the"
            " enemy's).%s" % (nl, nl))
    return head + t


def fr_script_txt(t, dress=None):
    """+ the crowd's scripts. The enemy scripts stay listed: a creature whose script is not listed gets "default"
    before fr_mode.c FR3 (fr_spawn_gate) sees the name, so an enemy spawned by an untouched level script (area B's
    level2 ATSTtrooper) would be built instead of stopped."""
    nl = '\r\n' if '\r\n' in t else '\n'
    keep = t.split(nl)
    while keep and not keep[-1].strip(): keep.pop()
    have = {l.split()[0].lower() for l in keep if l.split()}
    add = [n for n in (CROWD,) + CROWD_COMBAT + ((CROWD2,) if dress and 'room2' in dress else ()) if n.lower() not in have]
    print('  script.txt: + %s' % add)
    return nl.join(keep + add) + nl


def fr_level_scp(t, dress):
    """Keep the area's start-up state (Base: doors, locator groups); replace the rest by the free-roam crowd."""
    nl = '\r\n' if '\r\n' in t else '\n'
    a = t.index('state Base'); e = t.index(nl + 'state ', a)
    base = t[:e].rstrip() + nl
    talk, spawn = dress.get('talk', 'Talk'), dress.get('spawn', 'Spawn')
    r2 = dress.get('room2')
    # the crowd's locator groups, where the area's own start-up does not add them (area D: MissionTalk, HSpawnRight).
    # In Base, which every start runs (in free play Base goes straight to Update, past Start)
    groups = [g for g in (talk, spawn, r2 and r2['talk']) if g]
    adds = ''.join('\t\tAddLocatorGroup "name=%s"%s' % (g, nl) for g in dict.fromkeys(groups)
                   if ('addlocatorgroup "name=%s"' % g.lower()) not in base.lower())
    if r2:
        assert base.count('if AlwaysTrue == 1 goto Update') == 1
        base = base.replace('if AlwaysTrue == 1 goto Update', 'if AlwaysTrue == 1 goto Start')
    if adds:
        i = base.index('Actions', base.index('state Base')); i = base.index('{', i) + 1
        i = base.index(nl, i) + len(nl)
        base = base[:i] + adds + base[i:]
    def cc(ty, st, ex='', grp=None, scr=CROWD):
        return '\t\tCreateCreatures %s"locator_group=%s" "type=%s" "script=%s" "addtoset=%d"%s%s' % (
            '"mingroupsize=1" "maxgroupsize=2" ' if st == 2 and not ex else '', grp or talk, ty, scr, st, ex, nl)
    def cc2(ty, st, ex=''): return cc(ty, st, ex, r2['talk'], CROWD2)
    def state(name, body, cond=''):
        return '%sstate %s {%s\tConditions {%s%s\t}%s\tActions {%s%s\t}%s}%s' % (nl, name, nl, nl, cond, nl, nl, body, nl, nl)
    out = base + nl + ("//Free roam (make_night_area.py): no enemies, a crowd with the Cantina crowd's script%s"
                       "//Set 2 : citizens, aliens, jawas    Set 3 : sandtroopers    Set 5 : the hangar (area D)%s" % (nl, nl))
    out += state('Start', ''.join('\t\tTriggerBlowUp "name=%s"%s' % (b, nl) for b in dress.get('blowups', ()))
                 + ''.join(cc(ty, 2) for ty, n in dress['start'] for _ in range(n))
                 + ''.join(cc(TROOPER, 3) for _ in range(dress['troopers']))
                 + (''.join(cc2(ty, 5, ' "groupsize=1"') for ty, n in r2['start'] for _ in range(n)) if r2 else '')
                 + '\t\tSetState "Update"' + nl)
    if not r2:
        out += state('Update', '', ''.join('\t\t%s%s' % (c, nl) for c in dress.get('update_extra', ()))
                     + '\t\tif NumInSetAlive "3" < %d goto ReinforceTrooper%s' % (dress['troopers'], nl)
                     + '\t\tif Random < 0.35 and%s\t\tif NumInSetAlive "2" < %d goto ReinforceCitizenAlien%s'
                     '\t\tif NumInSetAlive "2" < %d goto ReinforceCitizen%s' % (nl, dress['crowd'], nl, dress['crowd'], nl))
    else:
        # A second room (area D's hangar with the Falcon; 2026-12-16: its crowd respawns properly). As the
        # Cantina's main room (map level1.scp Update_MainRoom): one at a time, a timer of 1..3 s between them
        # (ResetTimer on entering Update), so the street (set 2, out of view only) can no longer starve the hangar
        # (set 5): the hangar first while a player is in it (trigger "Hangar"), at its own spawn points and without
        # "off_screen" (in the hangar those are all in view: nobody came back), else the two take turns.
        T = '\t\tif Timer > 0 and' + nl
        out += state('Update', '\t\tResetTimer "mintime=-3" "maxtime=-1"' + nl,
                     ''.join('\t\t%s%s' % (c, nl) for c in dress.get('update_extra', ()))
                     + T + '\t\tif EitherPlayerInTriggerArea "%s" == 1 and%s' % (r2['trigger'], nl)
                     + '\t\tif Random < 0.4 and%s\t\tif NumInSetAlive "5" < %d goto ReinforceRoom2NearAlien%s' % (nl, r2['crowd'], nl)
                     + T + '\t\tif EitherPlayerInTriggerArea "%s" == 1 and%s' % (r2['trigger'], nl)
                     + '\t\tif NumInSetAlive "5" < %d goto ReinforceRoom2Near%s' % (r2['crowd'], nl)
                     + T + '\t\tif NumInSetAlive "3" < %d goto ReinforceTrooper%s' % (dress['troopers'], nl)
                     + T + '\t\tif Random < 0.5 and%s\t\tif NumInSetAlive "5" < %d goto ReinforceRoom2%s' % (nl, r2['crowd'], nl)
                     + T + '\t\tif Random < 0.35 and%s\t\tif NumInSetAlive "2" < %d goto ReinforceCitizenAlien%s' % (nl, dress['crowd'], nl)
                     + T + '\t\tif NumInSetAlive "2" < %d goto ReinforceCitizen%s' % (dress['crowd'], nl)
                     + T + '\t\tif NumInSetAlive "5" < %d goto ReinforceRoom2%s' % (r2['crowd'], nl))
    for name, ty, st in (('ReinforceCitizen', 'MosEisleyCitizen', 2), ('ReinforceCitizenAlien', 'cantinaaliens', 2),
                         ('ReinforceTrooper', TROOPER, 3)):
        # like the Cantina's top-up (Spawn_MainRoom): one at a time, at an entrance, out of view
        line = cc(ty, st, ' "groupsize=1" "off_screen" "nearest_player"').replace('"locator_group=%s"' % talk, '"locator_group=%s"' % (spawn or talk))
        out += state(name, line + '\t\tSetState "Update"' + nl)
    # (the player's unlocked characters, LSW2 and LSW1, join the crowd from lsw1_crowd.c: ids past 255 cannot go
    # through CreateCreatures, whose type list is bytes)
    if r2:
        out += state('ReinforceRoom2', cc2('MosEisleyCitizen', 5, ' "groupsize=1" "off_screen"') + '\t\tSetState "Update"' + nl)
        out += state('ReinforceRoom2Near', cc2('MosEisleyCitizen', 5, ' "groupsize=1"') + '\t\tSetState "Update"' + nl)
        out += state('ReinforceRoom2NearAlien', cc2('cantinaaliens', 5, ' "groupsize=1"') + '\t\tSetState "Update"' + nl)
    for k in dress.get('keep_states', ()):
        i = t.index(nl + 'state ' + k); j = t.find(nl + 'state ', i + 1)
        out += t[i:j if j > 0 else len(t)].rstrip() + nl
    if 'goto MissionMode' in base: out += state('MissionMode', '')
    print('  level.scp: start %s + %d %s, keep %d + %d alive, no enemies'
          % (dress['start'], dress['troopers'], TROOPER, dress['crowd'], dress['troopers']))
    return out


AI2_CREATURE = 0xa5                       # + 16 per trigger name (u8 count at +0x84)


def ai2_size(d, j): return AI2_CREATURE + 16 * d[j + 0x84]


def ai2_name(d, j):
    nm = d[j:j + 16].split(b'\0')[0]
    return nm.decode() if len(nm) > 1 and all(32 < c < 127 for c in nm) and d[j + len(nm)] == 0 else None


def ai2_creatures(d):
    """(start of the creature list, [record offsets]): {name, script, char, ..}[n] after a u32 count."""
    for j in range(4, len(d) - AI2_CREATURE):
        if not (ai2_name(d, j) and ai2_name(d, j + 16) and ai2_name(d, j + 32)): continue
        n = struct.unpack_from('<I', d, j - 4)[0]
        if not 0 < n < 200: continue
        recs, k = [], j
        for _ in range(n):
            if k + AI2_CREATURE > len(d) or not (ai2_name(d, k) and ai2_name(d, k + 16)): break
            recs.append(k); k += ai2_size(d, k)
        if len(recs) == n: return j, recs
    raise SystemExit('ai2: creature list not found')


def ai2_locators(d):
    """name -> (x, y, z, nav node): LSW2 locator records {name[16], pos[3], yaw u16, u16, node u16, ..} of 0x2e."""
    out = {}
    for m in re.finditer(rb'(?<![A-Z0-9_])(?:TALK|SPAWN|WALK|WOMPRAT|STORM_\w+|PARK_LOC|EXIT_BASE|MISSIONTALK|PATROL|HANGAR|OUTOFWAY)[_0-9A-Z]*\x00', d, re.I):
        i = m.start()
        out[d[i:i + 16].split(b'\0')[0].decode().upper()] = struct.unpack_from('<3f', d, i + 16) + (struct.unpack_from('<H', d, i + 32)[0],)
    return out


def auto_lamps(d, groups=('TALK', 'SPAWN')):
    lamps = []
    for name, (x, y, z, _) in sorted(ai2_locators(d).items()):
        if not name.startswith(tuple(groups)): continue
        if not all(abs(v) < 500 for v in (x, y, z)) or (abs(x) < 0.01 and abs(z) < 0.01): continue   # a name inside other data
        if all((x - a) * (x - a) + (z - c) * (z - c) >= 9 for a, _, c, _ in lamps): lamps.append((x, y, z, 2.4))
    return lamps


def night_ai2(d, dress):
    start, recs = ai2_creatures(d)
    d = bytearray(d); k = 0
    for j in recs:                                   # placed citizens join the crowd
        if ai2_name(d, j + 16).lower() == 'citizen':
            d[j + 16:j + 32] = CROWD.encode().ljust(16, b'\0'); k += 1
    d = bytes(d); end = recs[-1] + ai2_size(d, recs[-1])
    # placed enemies are removed (a script missing from script.txt falls back to "default" before FR3 sees its name)
    drop = lambda j: ai2_name(d, j + 16).lower() in ENEMY_SCRIPTS or ai2_name(d, j) in dress.get('drop', ())
    gone = [ai2_name(d, j) for j in recs if drop(j)]
    keep = [j for j in recs if not drop(j)]
    for n in dress.get('drop', ()):
        if n not in gone: raise SystemExit('ai2: %s to drop not found' % n)
    locs = ai2_locators(d); add = b''.join(d[j:j + ai2_size(d, j)] for j in keep)
    for name, tpl, char, x, z, yaw in dress['creatures']:
        t = [j for j in recs if ai2_name(d, j) == tpl]
        if len(t) != 1: raise SystemExit('ai2: template %s found %d times' % (tpl, len(t)))
        r = bytearray(d[t[0]:t[0] + ai2_size(d, t[0])])
        best = min(locs.items(), key=lambda kv: (kv[1][0] - x) * (kv[1][0] - x) + (kv[1][2] - z) * (kv[1][2] - z))
        r[0:16] = name.encode().ljust(16, b'\0'); r[32:48] = char.encode().ljust(16, b'\0')
        struct.pack_into('<3f', r, 0x40, x, best[1][1], z)
        struct.pack_into('<H', r, 0x4c, yaw); struct.pack_into('<H', r, 0x4c + 0x17, best[1][3])
        add += bytes(r)
    print('  ai2: %d creatures, %d citizens -> %s, - %s, + %s' % (len(recs), k, CROWD, ', '.join(gone) or 'none',
                                                              ', '.join(c[0] for c in dress['creatures']) or 'none'))
    return d[:start - 4] + struct.pack('<I', len(keep) + len(dress['creatures'])) + add + d[end:]


def main():
    a = sys.argv[1:]

    level_dir = 'episode_iv/moseisley_fr'
    hub = None                                       # the Cantina's ai folder (default: next to the area's level)
    if '--hub' in a: i = a.index('--hub'); hub = a[i + 1]; del a[i:i + 2]
    if '--level-dir' in a: i = a.index('--level-dir'); level_dir = a[i + 1]; del a[i:i + 2]
    src, out = a
    name = os.path.basename(os.path.normpath(src)).lower()
    arch = 'levels/%s/%s' % (level_dir, name)
    pairs = []; pend = {}
    dress = DRESS.get(name)
    global NIGHT_TINT, LIGHT_TINT
    if dress and 'tint' in dress: NIGHT_TINT, LIGHT_TINT = dress['tint'], dress['light_tint']
    lamps = dress['lamps'] if dress else ()
    if lamps == 'auto':
        lamps = auto_lamps(open(os.path.join(src, 'ai', name + '.ai2'), 'rb').read(), dress.get('lamp_groups', ('TALK', 'SPAWN')))
        print('  lamps (auto): %s' % [(round(x, 2), round(z, 2)) for x, _, z, _ in lamps])
    for root, _, files in os.walk(src):
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(root, f), src).replace('\\', '/').lower()
            dst = os.path.join(out, arch, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
            b = open(os.path.join(root, f), 'rb').read()
            if rel == name + '.psc': b = no_splines(night_psc(b, lamps), dress.get('no_splines', ()) if dress else ())
            elif dress and rel == 'ai/level.scp': b = fr_level_scp(b.decode('latin-1'), dress).encode('latin-1')
            elif dress and rel == 'ai/script.txt': b = fr_script_txt(b.decode('latin-1'), dress).encode('latin-1')
            elif dress and rel == 'ai/%s.ai2' % name: b = night_ai2(b, dress)
            elif rel == name + '.rtl': b = night_rtl(b)
            elif rel == name + '.txt':
                t_ = night_txt(b.decode('latin-1'), dress and dress.get('music'))
                b = (no_minikit_cuts(t_) if dress else t_).encode('latin-1')
            elif dress and rel == name + '.cns': b = no_minikits(b)
            elif dress and rel in ['ai/%s.scp' % n for n in dress.get('idle_scripts', ())]:
                nl_ = b'\r\n' if b'\r\n' in b else b'\n'
                b = nl_.join([b'//%s: free roam (make_night_area.py): idle, none of its story spawns' % rel.encode(),
                              b'state Base {', b'\tConditions {', b'\t}', b'\tActions {', b'\t}', b'}', b''])
                print('  %s: idle' % rel)
            if dress and (dress.get('exit_door') or dress.get('arrival_door')) and rel in (name + '.psc', name + '.txt'):
                pend[rel] = (dst, b); continue
            open(dst, 'wb').write(b)
            pairs.append('%s/%s=%s' % (arch, rel, os.path.abspath(dst)))
    if pend:                                         # the exit door: in the .psc (spline) and the .txt (door entry)
        (pd, pb), (td, tb) = pend[name + '.psc'], pend[name + '.txt']
        pb, t_ = (add_exit_door(pb, tb.decode('latin-1'), dress['exit_door']) if dress.get('exit_door') else
                  add_arrival_door(pb, tb.decode('latin-1'), dress['arrival_door']))
        for rel, (dst, b) in ((name + '.psc', (pd, pb)), (name + '.txt', (td, t_.encode('latin-1')))):
            open(dst, 'wb').write(b); pairs.append('%s/%s=%s' % (arch, rel, os.path.abspath(dst)))
    if dress:                                        # the Cantina crowd's scripts
        hub = hub or os.path.join(src, '..', '..', '..', 'map', 'map', 'ai')
        for n in (CROWD,) + CROWD_COMBAT + ((CROWD2,) if 'room2' in dress else ()):
            rel = 'ai/%s.scp' % n.lower(); dst = os.path.join(out, arch, rel)
            b = open(os.path.join(hub, ('party' if n in (CROWD, CROWD2) else n.lower()) + '.scp'), 'rb').read()
            if n == CROWD: b = fr_crowd_scp(b.decode('latin-1'), dress.get('talk', 'Talk'), dress.get('spawn', 'Spawn')).encode('latin-1')
            if n == CROWD2: b = fr_crowd_scp(b.decode('latin-1'), dress['room2']['talk'], None).encode('latin-1')
            open(dst, 'wb').write(b); pairs.append('%s/%s=%s' % (arch, rel, os.path.abspath(dst)))
    p = os.path.join(out, 'pairs_night_%s.txt' % name)
    open(p, 'w').write('\n'.join(pairs) + '\n')
    print('%d files -> %s (%s)' % (len(pairs), os.path.join(out, arch), p))


if __name__ == '__main__':
    main()
