"""Issue #30: LSW1's vehicle character scenes (src/lsw1_charscn.c).

LSW1 draws some vehicles (failedneg_outro's "MTT", ...) with their character scene chars\\X\\X.gsc, the whole body;
without it the port showed only the .ghg pieces (the MTT's door and droid rack, no hull). LSW1's area set-up loads the
scenes its area flags ask for; lsw1_charscn.c loads them (src/l1charscn_mask.h, from tools/mk_charscn.py) into the
area's character-scene slots (+0x170 / +0x180 / +0x190) like TT's 0xff2c0 does for the Falcon, Slave I and the
shuttle, and hands them to the game's vehicle-scene draw 0xfd9d4.

Warps to areas and checks, after the area's set-up, that exactly the scenes of l1charscn_mask.h were loaded
(lsw1_charscn_loaded, one bit per vehicle), that the slots hold them and that none was left out for want of a slot;
in the cut areas it also waits until each one reaches the draw (lsw1_charscn_drawn_bits). 265 (Gunship_A, the player's
gunship) loads nothing, as in LSW1; then an LSW2 area: nothing loaded there. FIX=0 turns lsw1_charscn_on off:
nothing is loaded or drawn (the bug).
#120: the game's chars\royalnaboostarship\royalnaboostarship.psc must be LSW1's converted hull, not TT's leftover from
the LSW2 archive (pink stripes, no engine pods): the archive's file is compared with LSW2's original
(LSW1-PSP/work/lsw2psp) before the game starts.

Run: LT_PORT=45011 PPSSPP_HEADLESS=... PPSSPP_GRAPHICS=null python -u check_charscn.py
"""
import os, re, sys
T = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(T, '..', '..', 'tools')); sys.path.insert(0, T)
import check_level_end as C

FIX = os.environ.get('FIX', '1') != '0'
VEH = ['mtt', 'att', 'republicgunship', 'gunganbongo', 'royalnaboostarship']     # bit order of lsw1_charscn_loaded
MASK = {}                                        # area id -> l1cs_mask bits, as the build has them
for ln in open(os.path.join(T, '..', '..', 'src', 'l1charscn_mask.h')):
    mm = re.match(r'\s*0x([0-9a-f]+),\s*/\* (\d+) ', ln)
    if mm: MASK[int(mm.group(2))] = int(mm.group(1), 16)
AREAS = [202,                                    # FailedNeg_Outro: the issue's cutscene (MTT)
         207,                                    # Gungan_C, a play area (MTT)
         211, 212,                               # Rescue_Intro1 (MTT, ATT), Rescue_Intro2 (ATT, Gungan bongo)
         220,                                    # PodRace_Arrival1 (Royal Naboo starship)
         252,                                    # Factory_Intro2: #120's cut (Royal Naboo starship in flight)
         231,                                    # Retake_Intro2 (ATT)
         265]                                    # Gunship_A: none (LSW1 never loads republicgunship.gsc)
CASES = [(a, {VEH[i] for i in range(len(VEH)) if MASK[a] >> i & 1}) for a in AREAS]
CUT_AREAS = (202, 211, 212, 220, 231, 252)      # cut-type areas: their cut plays on arrival
LSW2_AREA = 54                                   # an LSW2 area of the regression sweep: nothing loaded


def hull_check():
    """#120: which Royal Naboo starship hull the game's archive holds (LSW1's conversion, not TT's)"""
    sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools')); from ttdat import TTDat
    d = TTDat(os.path.join(C.lt.GAME, 'PSP_GAME', 'USRDIR', 'pspdat.dat'))
    nm = 'chars/royalnaboostarship/royalnaboostarship.psc'
    if nm not in d.files: return 'the archive has no %s' % nm
    tt = open(os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw2psp', *nm.split('/')), 'rb').read()
    got = d.read(nm)
    print('royalnaboostarship.psc: %d bytes, %s' % (len(got), "TT's leftover (the bug)" if got == tt else "LSW1's hull"), flush=True)
    return "royalnaboostarship.psc is TT's leftover, not LSW1's hull" if got == tt and FIX else None


def main():
    bad = list(filter(None, [hull_check()]))
    lt = C.lt; f = C.start(); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
    G = lambda a: a + 0x08804000
    CUR = G(0x25c4a0)                                                    # GAME_cur_area
    if not FIX: f.write_u32(G(S['lsw1_charscn_on']), 0)
    for area, want in CASES + [(LSW2_AREA, set())]:
        f.write_u32(G(S['lsw1_charscn_loaded']), 0xdead); f.write_u32(G(S['lsw1_charscn_full']), 0)
        lsw1 = area != LSW2_AREA
        for k in range(900):
            if k % 120 == 0:                     # (re)request: a cutscene still playing can override the warp
                if lsw1: f.write_u32(S['from_diner'] + 0x08804000, next(l['id'] for l in C.man['levels'] if area in l['areas']))
                f.write_u32(lt.NEXT_LEVEL, area)
            if lt.area(f) == area: break
            f.wait_frames(5)
        else:
            bad.append('area %d never loaded' % area); continue
        f.wait_frames(30)
        got = U(G(S['lsw1_charscn_loaded'])); full = U(G(S['lsw1_charscn_full']))
        a = U(CUR); slots = [U(a + 0x170 + 16 * k) for k in range(3)] if a else []
        names = {VEH[i] for i in range(len(VEH)) if got != 0xdead and got >> i & 1}
        exp = want if FIX else set()
        print('area %d: loaded %s (raw %s) full %x slots %s expected %s' % (area, sorted(names), hex(got), full,
              [hex(x) for x in slots], sorted(exp)), flush=True)
        if lsw1 and FIX and got == 0xdead: bad.append('area %d: the hook did not run' % area)
        if names != exp: bad.append('area %d: loaded %s, expected %s' % (area, sorted(names), sorted(exp)))
        if full: bad.append('area %d: no free slot (%x)' % (area, full))
        if lsw1 and sum(1 for x in slots if x) != len(exp): bad.append('area %d: %d slots in use, expected %d' % (area, sum(1 for x in slots if x), len(exp)))
        if area in CUT_AREAS:                    # a cut plays: each vehicle reaches the game's vehicle-scene draw
            for k in range(12):                  # warping here from the start plays the opening crawl first (crawl flag
                if U(G(0x25c49c)) != 1 and k > 1: break   # gp-0x63cc, see check_crawl.py): skip it with START
                f.press('start'); f.wait_frames(30)
            f.write_u32(G(S['lsw1_charscn_drawn_bits']), 0)
            for k in range(400):
                if (FIX and U(G(S['lsw1_charscn_drawn_bits'])) == got) or lt.area(f) != area: break
                f.wait_frames(5)
            db = U(G(S['lsw1_charscn_drawn_bits'])); dn = {VEH[i] for i in range(len(VEH)) if db >> i & 1}
            print('area %d: drawn %s (polls %d, area %d)' % (area, sorted(dn), k, lt.area(f)), flush=True)
            if dn != exp: bad.append('area %d: drawn %s, expected %s' % (area, sorted(dn), sorted(exp)))
    print('RESULT %s %s' % ('PASS' if not bad else 'FAIL', '; '.join(bad) if bad else
          ('vehicle scenes loaded and drawn as LSW1 does' if FIX else 'FIX=0: no vehicle scene loaded or drawn (the bug)')), flush=True)
    __import__('killmine').killmine()


if __name__ == '__main__':
    main()
