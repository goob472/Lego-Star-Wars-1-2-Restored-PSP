"""Issue #157: Count Dooku has his hair in his entrance cutscene. PASS/FAIL from memory.

Cruiser_C (area 272) plays ep3_cruiser_enterdooku on entry. Its track for Dooku names parts 0 and 2 (mask 5); the hair of
LSW2's model is part 5. src/l1_cuthair.c adds it at the cutscene's part list call: the mask drawn is 0x25.
The area plays the cutscene once; it is not skipped here.
  tools\\venv\\Scripts\\python.exe work\\lsw1_levels\\build\\test\\check_dooku_hair_157.py [capture prefix]
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import emuclock as time   # game-time waits (see emuclock.py)
import check_level_end as C
lt = C.lt; f = C.start(); U = f.read_u32
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
AREA, DOOKU, CUT = 272, 98, 0x25dec8
res = []; cap = sys.argv[1] if len(sys.argv) > 1 else None


def check(name, good, **kw):
    res.append(bool(good)); print('%-56s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    lv = next(l for l in C.man['levels'] if AREA in l['areas']); n0 = U(G(S['l1ch_added']))
    for k in range(900):
        if k % 120 == 0: f.write_u32(G(S['from_diner']), lv['id']); f.write_u32(lt.NEXT_LEVEL, AREA)
        if lt.area(f) == AREA: break
        f.wait_frames(5)
    for k in range(900):                    # loading: "next area" stays set until the area has started
        if U(CUT) or U(lt.NEXT_LEVEL) == 0xffffffff: break
        f.wait_frames(5)
    # a warp can still hold its "next area" on the area's second frame, when lsw1_setpiece.c starts the entry cutscene:
    # once it is clear, give that code its second frame again
    for k in range(400):
        if U(CUT): break
        if U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000 and k % 60 == 20:
            f.write_u32(G(S['l1s_entry_done']), 0); f.write_u32(G(S['l1s_entry_frames']), 1)
        f.wait_frames(3)
    check('Cruiser_C: the entrance cutscene plays', U(CUT), area=lt.area(f))
    t = U(U(0x25bec8) + 0x20) + DOOKU * 0x48; data = U(t + 0x20)
    check("Dooku's settings: hair layer 5", f.read(data + 0x113, 1)[0] == 5, default=hex(U(data + 0xa4)))
    seen = set(); shots = 0
    for k in range(300):
        n = U(G(S['l1ch_added']))
        if n != n0: seen.add(struct.unpack('<3I', f.read(G(S['l1ch_last']), 12)))
        if cap and n != n0 and k % 12 == 0 and shots < 6:
            import wincap; wincap.grab('%s%d.png' % (cap, shots), 1.0); shots += 1
        if not U(CUT): break
        f.wait_frames(6)
    check('Dooku: mask 5 drawn as 0x25 (parts 0, 2 and the hair)', seen == {(DOOKU, 5, 0x25)}, seen=[(a, hex(b), hex(c)) for a, b, c in seen], draws=U(G(S['l1ch_added'])) - n0)
    n1 = U(G(S['l1ch_added'])); f.wait_frames(60)
    check('after the cutscene nothing is added', not U(CUT) and U(G(S['l1ch_added'])) == n1)
finally:
    __import__('killmine').killmine()
good = all(res) and len(res) == 4
print('PASS' if good else 'FAIL', '%d/%d' % (sum(res), len(res))); sys.exit(0 if good else 1)
