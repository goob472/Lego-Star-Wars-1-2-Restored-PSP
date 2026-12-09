r"""No ambient NPCs in the Cantina's bounty-hunter / boss-door room ("Jabba's room", hub Area 1).

    python hub_ambient.py BASE_PSPDAT OUT_DIR      -> OUT_DIR\files\levels\map\map\ai\{level1,party}.scp + OUT_DIR\pairs_hubai.txt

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


AI2 = 'levels/map/map/ai/map.ai2'
# Jabba's script (jabba.scp) walks him from JabbaSpawn to the locators Jabba_1 then Jabba_2, which lie on the two chairs
# the seated Han Solo / Greedo use (chairs (24.649, -20.601) and (24.760, -20.991)): he stood on them and shoved both
# off (owner, 2026-12-09: keep Jabba, move his two spots away from the chairs). Record: name[16], then x, y, z floats.
JABBA_SPOTS = {b'JABBA_1': ((24.84, 0.01, -20.66), (25.35, 0.01, -19.95)),      # name: (original, new)
               b'JABBA_2': ((24.65, 0.01, -20.95), (25.50, 0.01, -20.35))}


def edit_ai2(d):
    import struct
    d = bytearray(d)
    for name, (old, new) in JABBA_SPOTS.items():
        i = d.find(name + bytes(1))
        if i < 0 or d.find(name + bytes(1), i + 1) >= 0: raise SystemExit('hub_ambient: map.ai2: locator %s not found exactly once' % name.decode())
        cur = struct.unpack_from('<3f', d, i + 16)
        if all(abs(a - b) < 0.02 for a, b in zip(cur, new)): continue          # already moved
        if not all(abs(a - b) < 0.02 for a, b in zip(cur, old)): raise SystemExit('hub_ambient: map.ai2: %s is at %s, expected %s' % (name.decode(), cur, old))
        struct.pack_into('<3f', d, i + 16, *new)
    return bytes(d)


def main():
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    from ttdat import TTDat
    base, out = sys.argv[1], os.path.abspath(sys.argv[2])
    d = TTDat(base); pairs = []
    for name, fn in ((L1, edit_level1), (PARTY, edit_party)):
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
    pairs.append('%s=%s' % (AI2.replace('/', chr(92)), dst)); print('  %s: Jabba_1 / Jabba_2 moved off the chairs' % AI2)
    open(os.path.join(out, 'pairs_hubai.txt'), 'w', encoding='utf-8').write('\n'.join(pairs) + '\n')
    print('hub_ambient: %s' % os.path.join(out, 'pairs_hubai.txt'))


if __name__ == '__main__':
    main()
