"""#62: TC-14 is drawn without its second (chrome) pass. A base material whose link (PSP 0x26c) names another material
is drawn again with it; TC-14's is an additive env map (texture from the normals, depth GEQUAL, no depth write), and on
PPSSPP it drops out in patches that change every frame: the stomach print and the head flickered. The build installs
TC-14 (LSW2's tc14.phg, which the LSW1 levels use, and the converted l1tc14.phg) with every link -1
(ghg2phg.drop_second_pass).
Checks: (1) both .phg in the game archive have no material with a link; (2) Negotiations_A (TC-14 in its character
list) loaded: TC-14's material records in memory have no linked material (0x26c = 0).
FIX=0 skips (1), for running against an old build: (2) then finds the links.
usage: python chrome_pass.py"""
import os, sys, struct, base64
T = os.getcwd(); sys.path.insert(0, os.path.join(T, '..', '..', 'tools')); sys.path.insert(0, T)
sys.path.insert(0, os.path.join(T, '..', '..', '..', '..', 'LSW1-PSP', 'tools'))
from ttdat import TTDat
FIX = os.environ.get('FIX', '1') != '0'
GAME = os.path.realpath(os.path.join(T, '..', '..', '..', 'testgame', 'LSW2_LSW1_levels'))
ok = True
if FIX:
    d = TTDat(os.path.join(GAME, 'PSP_GAME', 'USRDIR', 'pspdat.dat'))
    for cn in ('tc14', 'l1tc14'):
        b = d.read('chars/protocoldroids/%s.phg' % cn)
        n = struct.unpack_from('<I', b, 0x10)[0]; t = struct.unpack_from('<I', b, 0x14)[0]
        links = [struct.unpack_from('<i', b, struct.unpack_from('<I', b, t + 4 * i)[0] + 0x26c)[0] for i in range(n)]
        good = all(x == -1 for x in links); ok &= good
        print('%-7s materials %d links %s: %s' % (cn, n, links, 'ok' if good else 'WRONG'), flush=True)
import check_level_end as C
lt = C.lt; f = C.start()
aid = C.AREA['negotiations_a']['id']
f.write_u32(lt.NEXT_LEVEL, aid)
reached = lt.wait_area(f, aid, 150, presses_max=0); f.wait_frames(240)
# TC-14 as loaded: its 7 material records (0x2e0 apart; attribute word +0x270: base 0x3e100000, five 0x3e100010, chrome
# 0x3f524512); the loader (0x32558) leaves +0x26c 0 for link -1, else a pointer to the linked material
found = []
for a in range(0x08800000, 0x0a000000, 0x10000):
    blk = f.read(a, 0x10000); i = blk.find(struct.pack('<I', 0x3e100000))
    while i >= 0:
        if i % 4 == 0:
            m0 = a + i - 0x270
            attrs = [f.read_u32(m0 + 0x2e0 * k + 0x270) for k in range(7)]
            if attrs == [0x3e100000] + [0x3e100010] * 5 + [0x3f524512]:
                found.append((m0, [f.read_u32(m0 + 0x2e0 * k + 0x26c) for k in range(6)]))
        i = blk.find(struct.pack('<I', 0x3e100000), i + 1)
good = bool(reached) and bool(found) and all(not any(L) for _, L in found); ok &= good
for m0, L in found: print('  TC-14 materials at %08x: links %s' % (m0, [hex(x) for x in L]), flush=True)
print('negotiations_a reached %s: TC-14 loaded %d time(s), second pass %s: %s'
      % (reached, len(found), 'none' if found and not any(any(L) for _, L in found) else 'present', 'ok' if good else 'WRONG'), flush=True)
__import__('killmine').killmine()
print('RESULT: %s' % ('PASS' if ok else 'FAIL'), flush=True)
