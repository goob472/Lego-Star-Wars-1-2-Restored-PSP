r"""No ambient NPCs in the Cantina's bounty-hunter / boss-door room ("Jabba's room", hub Area 1).

    python hub_ambient.py BASE_PSPDAT OUT_DIR      -> OUT_DIR\files\levels\map\map\ai\{level1,party}.scp + OUT_DIR\pairs_hubai.txt
    python hub_ambient.py BASE_PSPDAT OUT_DIR PAIRS.txt...   (the build's pair lists: accepted, no longer used, #63)

Owner request (2026-12-09): the random ambient NPCs walking through that room pushed the seated Han Solo and Greedo
off their chairs. Data only, no code, nothing at run time:
  level1.scp  Enter_JabbasRoom no longer creates the three type=RandomMap creatures, and Update_JabbasRoom no longer
              tops the room up (the Spawn_JabbasRoom branch is never taken). Jabba himself (type=JABBA) is unchanged.
  party.scp   while the player is in that room (Message "Area" == 1) a wandering NPC used to pick its idle and exit
              locators from the room's own groups (JabbasRoom / JabRoomSpawn): it now uses the main bar's (MainBar /
              MainRoomSpawn), so the NPCs that exist stay in the main bar.
The scripts are read from the base archive and edited here; every edit must match exactly once or the tool stops
(a different base archive than expected must not be half-edited).
"""
import math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools'))
L1 = 'levels/map/map/ai/level1.scp'
PARTY = 'levels/map/map/ai/party.scp'


def sub1(text, pattern, repl, what):
    out, n = re.subn(pattern, repl, text, flags=re.S)
    if n != 1: raise SystemExit('hub_ambient: %s: expected 1 match, found %d' % (what, n))
    return out


def edit_level1(t):
    t = sub1(t, r'(state Enter_JabbasRoom \{.*?Actions \{[^\n]*\n)(.*?)(\s*SetState "Update_JabbasRoom")',
             lambda m: m.group(1) + ''.join(l for l in m.group(2).splitlines(True) if 'CreateCreatures' not in l) + m.group(3),
             'level1.scp Enter_JabbasRoom')
    t = sub1(t, r'(state Update_JabbasRoom \{.*?if Message "Area" != 1 goto Update[^\n]*\n)\s*if Timer > 0 and[^\n]*\n\s*if NumInSetAlive "1" < 3 goto Spawn_JabbasRoom[^\n]*\n',
             lambda m: m.group(1), 'level1.scp Update_JabbasRoom top-up')
    return t


def edit_party(t):
    t = sub1(t, r'(state JabbasRoom_GetIdleLocator \{.*?GetLocatorFromGroup )"name=JabbasRoom"', lambda m: m.group(1) + '"name=MainBar"',
             'party.scp JabbasRoom_GetIdleLocator')
    t = sub1(t, r'(state JabbasRoom_GetExitLocator \{.*?GetLocatorFromGroup )"name=JabRoomSpawn"', lambda m: m.group(1) + '"name=MainRoomSpawn"',
             'party.scp JabbasRoom_GetExitLocator')
    # 2026-12-15: the crowd keeps the peace until a player starts a brawl. Its side was "default" (each
    # character's own: the baddies among the player's unlocked characters fought the goodies, and droids, on their own);
    # "neutral" as in the free-roam spaceport's crowd (make_night_area.py). The brawl still sets "goodiebaddie".
    t = sub1(t, r'SetSide "default"', 'SetSide "neutral"', 'party.scp Restart SetSide')
    # ... and from the start (Base; the stock script only sets a side in Restart, after a fight), as the spaceport's
    t = sub1(t, r'(state Base \{.*?SetOpponent "reset")(\r?\n)', lambda m: m.group(1) + m.group(2) + '\t\tSetSide "neutral"' + m.group(2),
             'party.scp Base SetSide')
    return t


# The Diner's guests use LSW1's own scripts (issue #63): LSW1 has no brawl there, so the Cantina's hit / brawl states
# that #43 copied into the Diner's party.scp (with LSW2's MapCombat) are no longer added. See lsw1_crowd.c (hits).


AI2 = 'levels/map/map/ai/map.ai2'
# Jabba's script (jabba.scp) walks him from JabbaSpawn to the locators Jabba_1 then Jabba_2, which lie on the two chairs
# the seated Han Solo / Greedo use (chairs (24.649, -20.601) and (24.760, -20.991)): he stood on them and shoved both
# off (owner, 2026-12-09: keep Jabba, move his two spots away from the chairs). Record: name[16], then x, y, z floats.
# Record: name[16], x, y, z floats, u16 heading (0x10000 = 360 deg, heading = atan2(dx, dz)), 6 bytes, 2 floats, u16 heading
# again (coarser in the original), u16. Owner 2026-12-09: Jabba on the RIGHT side behind Greedo, visible from the room
# and not facing the wall. The AI only walks where its nav data reaches (about x 25.1 on that side) and every route
# from the original spawn point passes a chair, so the spawn point and both standing spots are put together on one
# spot behind Greedo's back: 0.87 from Greedo's chair, 1.25 from Han's, 0.65 from the right wall; heading 311 deg =
# towards the middle of the room. He appears there and stays.
JABBA_SPOTS = {b'JABBASPAWN': ((25.00, 0.01, -19.43), (24.65, 0.01, -21.85), 0xdcf2),   # name: (original, new, heading)
               b'JABBA_1': ((24.84, 0.01, -20.66), (24.66, 0.01, -21.84), 0xdcf2),
               b'JABBA_2': ((24.65, 0.01, -20.95), (24.65, 0.01, -21.85), 0xdcf2)}


def edit_ai2(d):
    import struct
    d = bytearray(d)
    for name, (old, new, head) in JABBA_SPOTS.items():
        i = d.find(name + bytes(1))
        if i < 0 or d.find(name + bytes(1), i + 1) >= 0: raise SystemExit('hub_ambient: map.ai2: locator %s not found exactly once' % name.decode())
        cur = struct.unpack_from('<3f', d, i + 16)
        if not all(abs(a - b) < 0.02 for a, b in zip(cur, old)): raise SystemExit('hub_ambient: map.ai2: %s is at %s, expected %s' % (name.decode(), cur, old))
        struct.pack_into('<3f', d, i + 16, *new)
        struct.pack_into('<H', d, i + 28, head); struct.pack_into('<H', d, i + 42, head)
    return bytes(d)


JABBA = 'levels/map/map/ai/jabba.scp'


def edit_jabba(t):
    """jabba.scp walks him to Jabba_1 then Jabba_2. The alcove's only nav nodes lie on the two chairs ((24.80, -20.58)
    and (24.73, -21.15)), so ANY walk in there goes over the seated Han / Greedo: he stands at his spawn locator
    instead (same loop shape as the sitters' script)."""
    lines = t.splitlines(True); n = sum('GoToLocator' in l for l in lines)
    if n == 0 and 'Idle "5"' in t: return t                       # already edited
    if n != 2: raise SystemExit('hub_ambient: jabba.scp: expected 2 GoToLocator lines, found %d' % n)
    out = []; done = False
    for l in lines:
        if 'GoToLocator' in l:
            if not done: out.append(l[:len(l) - len(l.lstrip())] + 'Idle "5"' + l[len(l.rstrip(chr(13) + chr(10))):]); done = True
            continue
        out.append(l)
    return ''.join(out)


def edit_fr_falcon_door(psc):
    """FR Mos Eisley D: the finish door at the Falcon (door_finish_in, the way into the Diner) has a trigger plane only
    0.45 wide and 0.5 high, deep under the ship. 2026-12-09: larger and further out so it is easy to trigger:
    0.9 more at each end (2.25 wide), 1.2 high, moved 0.6 out of the ship, toward the hangar floor the players come
    from. (Not toward the door's own arrival points 5..8: those lie up the ramp, inside the ship, past a lip at about
    x 121.41 that stops a player walking in; moved that way, 2026-12-16 found, the plane could not be reached.)"""
    import struct
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'LSW1-PSP', 'tools'))
    import nu20
    psc = bytearray(psc); ch = {t: (p, s) for t, p, s in nu20.chunks(bytes(psc))[0]}
    np_, _ = ch['NTBL']; nlen = struct.unpack_from('<I', psc, np_ + 8)[0]; names = bytes(psc[np_ + 12:np_ + 12 + nlen])
    sp, _ = ch['SST0']; cnt = struct.unpack_from('<I', psc, sp + 8)[0]; o = sp + 16
    for _ in range(cnt):
        n, fl, no = struct.unpack_from('<HHI', psc, o)
        if names[no:names.index(bytes(1), no)].lower() == b'door_finish_in' and n >= 4:
            p = [list(struct.unpack_from('<3f', psc, o + 8 + 12 * i)) for i in range(4)]
            if abs(p[1][1] - 1.2) < 0.01: return bytes(psc)                        # already edited
            dx, dz = p[2][0] - p[1][0], p[2][2] - p[1][2]; L = math.sqrt(dx * dx + dz * dz)
            ux, uz = dx / L * 0.9, dz / L * 0.9
            for i in (0, 1): p[i][0] -= ux; p[i][2] -= uz
            for i in (2, 3): p[i][0] += ux; p[i][2] += uz
            # out of the ship: 0.6 along the plane's normal, away from the door's own arrival points (points 5..8, up
            # the ramp inside the ship), i.e. toward the hangar floor
            q = [struct.unpack_from('<3f', psc, o + 8 + 12 * i) for i in range(4, min(n, 8))]
            cx = sum(v[0] for v in q) / len(q) - (p[0][0] + p[3][0]) / 2; cz = sum(v[2] for v in q) / len(q) - (p[0][2] + p[3][2]) / 2
            nx, nz = -dz / L, dx / L
            if nx * cx + nz * cz > 0: nx, nz = -nx, -nz
            for i in range(4): p[i][0] += nx * 0.6; p[i][2] += nz * 0.6
            p[1][1] = p[2][1] = p[0][1] + 1.2
            for i in range(4): struct.pack_into('<3f', psc, o + 8 + 12 * i, *p[i])
            return bytes(psc)
        o += 8 + 12 * n
    raise SystemExit('hub_ambient: door_finish_in not found in moseisley_d.psc')


def main():
    if len(sys.argv) < 3: raise SystemExit(__doc__)
    from ttdat import TTDat
    base, out = sys.argv[1], os.path.abspath(sys.argv[2])
    d = TTDat(base); pairs = []
    for name, fn in ((L1, edit_level1), (PARTY, edit_party), (JABBA, edit_jabba)):
        src = d.read(name).decode('latin-1')
        if name == L1 and 'CreateCreatures "locator_group=JabbasRoom"' not in src and 'Enter_JabbasRoom' in src:
            new = src                                   # already edited base: keep
        else:
            new = fn(src)
        dst = os.path.join(out, 'files', *name.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(new.encode('latin-1'))
        pairs.append('%s=%s' % (name.replace('/', '\\'), dst))
        print('  %s: %d -> %d bytes' % (name, len(src), len(new)))
    src = d.read(AI2); new = edit_ai2(src)
    dst = os.path.join(out, 'files', *AI2.split('/')); open(dst, 'wb').write(new)
    pairs.append('%s=%s' % (AI2.replace('/', chr(92)), dst)); print('  %s: Jabba (spawn + two spots) moved to the right side behind Greedo' % AI2)
    FRD = 'levels/episode_iv/moseisley_fr/moseisley_d/moseisley_d.psc'
    try: src = d.read(FRD)
    except Exception: src = d.read(FRD.replace('moseisley_fr', 'moseisley'))
    dst = os.path.join(out, 'files', *FRD.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(edit_fr_falcon_door(src)); pairs.append('%s=%s' % (FRD.replace('/', chr(92)), dst))
    print('  %s: Falcon finish door trigger plane enlarged' % FRD)
    # LSW1's own credits list for the credits area after an LSW1 episode ending (src/lsw1_credits.c)
    cr = os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'work', 'lsw1', 'stuff', 'english_credits.txt')
    dst = os.path.join(out, 'files', 'stuff', 'text', 'lsw1_credits.txt'); os.makedirs(os.path.dirname(dst), exist_ok=True)
    open(dst, 'wb').write(open(cr, 'rb').read()); pairs.append('stuff/text/lsw1_credits.txt'.replace('/', chr(92)) + '=' + dst)
    # the Diner's own placed studs (5 silver, 1 gold): LSW1 .cns v9, which the PSP ignores -> v1 (cnsfile.py)
    sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'tools')); import cnsfile
    dn = 'levels/episode_iv/ending/episode4ending_a/episode4ending_a.cns'
    src = os.path.join(HERE, '..', '..', '..', 'LSW1-PSP', 'work', 'lsw1', 'levels', 'map', 'map_e', 'map_e.cns')
    dst = os.path.join(out, 'files', *dn.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
    cn, n = cnsfile.convert(open(src, 'rb').read()); open(dst, 'wb').write(cn); pairs.append(dn.replace('/', chr(92)) + '=' + dst); print('  Diner: %d placed studs' % n)
    open(os.path.join(out, 'pairs_hubai.txt'), 'w', encoding='utf-8').write('\n'.join(pairs) + '\n')
    print('hub_ambient: %s' % os.path.join(out, 'pairs_hubai.txt'))


if __name__ == '__main__':
    main()
