"""Doors whose scene pieces are set to play stay shut when the area starts, as in LSW1. PASS/FAIL from memory.

LSW1's obstacle reset clears the play flag of every door piece; the PSP's level start set it again, so these opened alone:
Negotiations_A field2 (red field, minikit room), Kamino_C r4_door4 (its three red fields), Factory_B r2_door_06.
1. each stays shut for 5 s with nobody near; 2. field2 opens when player 1 stands on its pad; r4_door4 and r2_door_06 open
when unlocked and played, as their panels do; 3. doors that LSW1 opens itself still do (Kamino_C jangofield01, level.scp);
4. Factory_B door_1 stays shut and opens for player 1; Factory_A door_1 stays shut and locked, even with player 1 at it, until
the enemies are beaten (level.scp: LockDoor, then OpenDoor at NumBaddies 0), and then opens;
5. Maul_D: the panel doors r2_door_01 / r2_door_02 and the droidekas' pad1 stay shut; r2_door_01 opens when unlocked.
usage: python check_door_start.py [maul_d]     maul_d: 5 alone, without it 1 to 4
"""
import os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; G = lambda x: x + 0x08804000; res = []; ok = lambda p: 0x08800000 < p < 0x0c000000
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}


def check(name, good, **kw):
    res.append(bool(good)); print('%-62s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


def go(area):
    aid = C.AREA[area]['id']; f.write_u32(G(S['from_diner']), next(l['id'] for l in C.man['levels'] if aid in l['areas'])); f.write_u32(lt.NEXT_LEVEL, aid)
    for k in range(900):
        if lt.area(f) == aid and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(300)


def door(name):
    a = U(lt.CUR_AREA); L = U(a + 0x250)
    for i in range(U(a + 0x1cc)):
        o = U(L + 4 * i)
        if C.cstr(f, o, 16).lower() == name: return o
    raise KeyError(name)


def frames(o):
    g = U(o + 0x20); r = U(g + 0x14); an = [U(r + 28 * q + 0xc) for q in range(f.read(g + 15, 1)[0])]
    return [round(struct.unpack('<f', f.read(a + 0x4c, 4))[0], 1) for a in an if ok(a)]


def shut(area, name):
    o = door(name); check('%s %s is shut' % (area, name), U(o + 0x24) == 0 and max(frames(o)) <= 1, state=U(o + 0x24), frames=frames(o)); return o


def stand(o, dy=0.2, secs=4):
    x, y, z = struct.unpack('<3f', f.read(o + 0x10, 12)); top = 1
    for k in range(int(secs * 10)):
        if k % 10 == 0: C.safe(f); f.teleport(x, y + dy, z, hold=0.05)
        f.wait_frames(6); top = max(top, *frames(o))
    return top


def unlocked(o):
    """what the panel does: the lock is off, the door is played"""
    for k in range(60):                                 # start mode 1 = plays at once (0x18c158); the port sets 6 again every frame
        f.write(o + 0x8b, bytes([f.read(o + 0x8b, 1)[0] & ~2])); f.write(o + 0x77, b'\x01'); f.wait_frames(1)
        if U(o + 0x24): break
    f.wait_frames(150); return max(frames(o))


def beat():
    """every enemy of the area loses his hit points and is hit: the script's NumBaddies goes to 0"""
    base = U(C.CHARS)
    for i in range(min(U(C.NCHARS), 64)):
        c = base + i * C.CSTRIDE
        if U(c + 0x20c) & 1 and i > 1: f.write_u32(c + 0x20c, U(c + 0x20c) & ~1)


PART = sys.argv[1:] == ['maul_d']; N = 4 if PART else 12


def maul_d():
    go('l1maul_d'); shut('Maul_D', 'r2_door_02'); shut('Maul_D', 'pad1'); o = shut('Maul_D', 'r2_door_01')
    t = unlocked(o); check('... unlocked it opens', t > 5, frame=t)


def others():
    go('negotiations_a'); o = shut('Negotiations_A', 'field2'); t = stand(o); check('... player 1 on the pad opens it', t > 10, frame=t)
    go('kamino_c'); o = shut('Kamino_C', 'r4_door4'); t = unlocked(o); check('... unlocked it opens', t > 10, frame=t)
    o = door('jangofield01'); check('Kamino_C jangofield01 is opened by the level script', U(o + 0x24) == 2, state=U(o + 0x24))
    go('factory_b'); o = shut('Factory_B', 'r2_door_06'); t = unlocked(o); check('... unlocked it opens', t > 10, frame=t)
    o = shut('Factory_B', 'door_1'); t = stand(o); check('... player 1 opens it', t > 5, frame=t)
    go('factory_a'); o = shut('Factory_A', 'door_1'); t = stand(o); check('... stays shut for player 1 while enemies are left', t <= 1, frame=t)
    beat(); f.wait_frames(240); t = max(frames(o)); check('... opens when they are beaten', t > 5, frame=t, state=U(o + 0x24))
try:
    f = C.start(); U = f.read_u32
    maul_d() if PART else others()
finally:
    __import__('killmine').killmine()
print('RESULT:', 'PASS' if len(res) == N and all(res) else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if len(res) == N and all(res) else 1)
