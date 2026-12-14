r"""No ambient NPCs in the Cantina's bounty-hunter / boss-door room ("Jabba's room", hub Area 1).

    python hub_ambient.py BASE_PSPDAT OUT_DIR      -> OUT_DIR\files\levels\map\map\ai\{level1,party}.scp + OUT_DIR\pairs_hubai.txt
    python hub_ambient.py BASE_PSPDAT OUT_DIR PAIRS.txt...   (the build's pair lists: where the Diner's own AI files come from)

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
import os, re, sys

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
    return t


DINER_AI = 'levels/episode_iv/ending/episode4ending_a/ai/'
# Issue #43 (owner): the Diner's guests behave as the Cantina's patrons when hit: destroyable, they fight back and the
# characters around them join the brawl. The engine side is lsw1_crowd.c (the hub's hit rules in the Diner); the script
# side is the Cantina's own states, copied here from LSW2's map\ai\party.scp of the base archive (no game data in this
# repository) into the Diner's party.scp, with the Cantina's walk state NonPartyStart read as the Diner's NormalUpdate.
# The party member (player 2's bot) runs the same script: EnterBrawl sends it back to PartyUpdate first, so a brawl
# never takes it in (owner, #43). Dexter and WA-7 have scripts of their own without these states.
# The end of a brawl (#43, reopened): NeutralEnterBrawl puts a neutral guest on side "goodiebaddie" (SetSide 0x1cb428:
# char +0x208 bit 0x10000, hostile to the players' side), and only Restart puts its own side back (SetSide "default").
# The Cantina's Brawl returns to its walk state, so a guest stayed hostile after its brawl timer ran out: player 2's
# bot (an AI-driven player) went on attacking those guests, and each of its blows (TakenHitFromPlayer) started the
# brawl again around them. In the Diner, Brawl ends in Restart (opponent reset, own side back), then NormalUpdate.
BRAWL_STATES = ('TakenHitFromPlayer', 'EnterBrawl', 'GeneralEnterBrawl', 'NeutralEnterBrawl', 'Brawl', 'FightBack', 'Restart')


def state_block(t, name):
    m = re.search(r'(?m)^state %s\s*\{' % re.escape(name), t)
    if not m: raise SystemExit('hub_ambient: Cantina party.scp: state %s not found' % name)
    i = m.end(); depth = 1
    while depth:
        if i >= len(t): raise SystemExit('hub_ambient: Cantina party.scp: state %s not closed' % name)
        depth += {'{': 1, '}': -1}.get(t[i], 0); i += 1
    return t[m.start():i]


def edit_diner_party(diner, cantina):
    nl = '\r\n' if '\r\n' in diner else '\n'
    cantina = cantina.replace('\r\n', '\n')
    for n in BRAWL_STATES:
        if re.search(r'(?m)^state %s\s*\{' % n, diner): raise SystemExit('hub_ambient: Diner party.scp already has state %s' % n)
    for n in ('NormalUpdate', 'PartyUpdate', 'Kill'):
        if not re.search(r'(?m)^state %s\s*\{' % n, diner): raise SystemExit('hub_ambient: Diner party.scp has no state %s' % n)
    add = []
    for n in BRAWL_STATES:
        b = re.sub(r'(?<![A-Za-z0-9_])NonPartyStart(?![A-Za-z0-9_])', 'Restart' if n == 'Brawl' else 'NormalUpdate',
                   state_block(cantina, n))
        if n == 'Brawl' and not (re.search(r'ReturnState=Restart\b', b) and re.search(r'(?m)^\s*if Timer > 0 goto Restart\b', b)):
            raise SystemExit('hub_ambient: Cantina party.scp: Brawl does not return to NonPartyStart')
        if n == 'EnterBrawl':
            b = sub1(b, r'(Conditions\s*\{[^\n]*\n)', lambda m: m.group(1) + '\t\tif IAmAPartyCharacter == 1 goto PartyUpdate\n', 'EnterBrawl party guard')
        add.append(b.replace('\n', nl))
    return diner.rstrip() + nl + nl + '//// Cantina brawl (LSW2 map\\ai\\party.scp, issue #43)' + nl + (nl + nl).join(add) + nl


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
    0.45 wide and 0.5 high, deep under the ship. Owner 2026-12-09: larger and further out so it is easy to trigger:
    0.9 more at each end (2.25 wide), 1.2 high, moved 0.6 out of the ship."""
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
            dx, dz = p[2][0] - p[1][0], p[2][2] - p[1][2]; L = (dx * dx + dz * dz) ** 0.5
            ux, uz = dx / L * 0.9, dz / L * 0.9
            for i in (0, 1): p[i][0] -= ux; p[i][2] -= uz
            for i in (2, 3): p[i][0] += ux; p[i][2] += uz
            # out of the ship: 0.6 along the plane's normal toward the door's own arrival points (points 5..8, outside)
            q = [struct.unpack_from('<3f', psc, o + 8 + 12 * i) for i in range(4, min(n, 8))]
            cx = sum(v[0] for v in q) / len(q) - (p[0][0] + p[3][0]) / 2; cz = sum(v[2] for v in q) / len(q) - (p[0][2] + p[3][2]) / 2
            nx, nz = -dz / L, dx / L
            if nx * cx + nz * cz < 0: nx, nz = -nx, -nz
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
    # Diner guests: the Cantina's hit / brawl states and its MapCombat script (#43). The Diner's own party.scp and
    # script.txt are the ones the build would install: from the last pair list that has them (the Diner's lists, then
    # pairs_lsw1.txt; given after the base / out arguments), else from the base archive (--diner-archive: it holds them)
    def diner_file(name):
        key = name.replace('/', chr(92)).lower()
        for lst in reversed(sys.argv[3:]):
            for ln in open(lst, encoding='utf-8', errors='replace'):
                k, eq, v = ln.strip().partition('=')
                if eq and k.lower() == key: return open(v, 'rb').read()
        return d.read(name)
    cant = d.read(PARTY).decode('latin-1'); dp = DINER_AI + 'party.scp'
    for name, data in ((dp, edit_diner_party(diner_file(dp).decode('latin-1'), cant).encode('latin-1')),
                       (DINER_AI + 'mapcombat.scp', d.read('levels/map/map/ai/mapcombat.scp'))):
        dst = os.path.join(out, 'files', *name.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data); pairs.append('%s=%s' % (name.replace('/', chr(92)), dst))
    st = diner_file(DINER_AI + 'script.txt').decode('latin-1')
    if not re.search(r'(?mi)^MapCombat\s*$', st): st = st.rstrip('\r\n') + '\r\nMapCombat\r\n'
    dst = os.path.join(out, 'files', *(DINER_AI + 'script.txt').split('/')); open(dst, 'wb').write(st.encode('latin-1'))
    pairs.append('%s=%s' % ((DINER_AI + 'script.txt').replace('/', chr(92)), dst)); print('  Diner: party.scp + %d Cantina brawl states, MapCombat' % len(BRAWL_STATES))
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
