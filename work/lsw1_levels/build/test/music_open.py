"""#61: Negotiations plays its music: the stream channel opens the track's file. The music manager (0x242d00: state,
+6 track now) asks the stream player (channels at *(0x25d3d4) + ch * 0x28154: +0x28010 path, +0x28110 file handle,
+0x28134 in use) to open disc0:/PSP_GAME/USRDIR/audio/_music/<name in music.txt>.at3. LSW2's disc spells
ep1_1_*.at3 / credits2m.at3 in lower case, and PPSSPP finds ISO files case-sensitively: listed as "Ep1_1_Quiet", the
open failed (0x80010002) and Negotiations was silent.
Loads each area in AREAS (default Negotiations_A; ids or names), waits for its music, and checks that the area was
reached and every channel in use has its file open (handle >= 0) and is the area's track (TRACK). Needs the ISO (a folder build on a case-insensitive disk does not show the fault).
usage: python music_open.py [area ...]"""
import os, sys, struct
if not os.environ.get('LT_GAME'):          # the ISO next to the test game folder (work/testgame/LSW2_LSW1_levels -> <out>)
    _iso = os.path.realpath(os.path.join(os.getcwd(), '..', '..', '..', 'testgame', 'LSW2_LSW1_levels')) + '.iso'
    if os.path.isfile(_iso): os.environ['LT_GAME'] = _iso
T = os.getcwd(); sys.path.insert(0, os.path.join(T, '..', '..', 'tools')); sys.path.insert(0, T)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32; B = 0x08804000
names = sys.argv[1:] or ['negotiations_a']
TRACK = {'negotiations_a': 'ep1_1_'}            # the file each area's music must come from (path substring)
res = []
for nm in names:
    nm = nm.lower(); aid = int(nm) if nm.isdigit() else C.AREA[nm]['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    reached = lt.wait_area(f, aid, 150, presses_max=0); print(nm, 'reached', reached, flush=True)
    f.wait_frames(240)
    st, now = struct.unpack_from('<h', f.read(B + 0x242d00, 8), 0)[0], struct.unpack_from('<h', f.read(B + 0x242d00, 8), 6)[0]
    base = U(B + 0x25d3d4); used = []
    for ch in range(2):
        c = base + ch * 0x28154
        if not U(c + 0x28134): continue
        path = f.read(c + 0x28010, 0x80).split(b'\0')[0].decode('latin-1'); h = struct.unpack('<i', f.read(c + 0x28110, 4))[0]
        used.append((path, h)); print('   channel %d %s  handle %s' % (ch, path, hex(h & 0xffffffff)), flush=True)
    want = TRACK.get(nm, '')
    if not want: print('  note: no expected track for %s: the channel paths are not checked' % nm)
    ok = bool(reached) and st == 4 and now >= 0 and bool(used) and all(h >= 0 for _, h in used) and \
        all(want in p.lower() for p, _ in used)
    print('  %-16s music state %d track %d: %s' % (nm, st, now, 'ok' if ok else 'WRONG'), flush=True)
    res.append(ok)
__import__('killmine').killmine()
print('RESULT: %s' % ('PASS' if res and all(res) else 'FAIL'), flush=True)
