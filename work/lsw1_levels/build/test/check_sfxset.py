"""Issue #121: LSW1's sound settings in LSW1's areas (src/lsw1_sfxset.c, tools/gen_sfxset.py).

A sound both games name kept LSW2's audio.cfg line, and since #64 LSW1's other recordings of such a sound took LSW2's
settings too: in LSW1's levels the minikit twinkle MK-Loop played at 12000 near 1 far 4 (LSW1: 16000 near 2 far 5),
blasters, doors, force fields and footsteps at LSW2's volumes.

Checks, from memory and the archive only:
  1. the archive: the five LSW1 footstep recordings LSW2's sound list never plays (FS_JWalkS2 ...) are LSW1's takes;
  2. in LSW1 areas (the Diner from the Cantina's pause menu, Negotiations_A 199, Factory_Intro2 252) every row of the generated table
     (OUT/gen/l1_sfxset.h) has LSW1's pri / volume / fcat / pan / pitch_rnd / volume_rnd / near / far in the sample table
     (0x31b2c0, 0x40 bytes a sample), MK-Loop among them with 16000 / 2 / 5;
  3. in an LSW2 area (54) every row has LSW2's values back (the built audio.cfg's line).
FIX=0 turns lsw1_sfxset_on off: LSW2's values in the LSW1 areas too (the bug).

Run: python -u check_sfxset.py   (windowed or PPSSPP_HEADLESS / PPSSPP_GRAPHICS=null like the other checks)
"""
import os, re, struct, sys
T = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(T, '..', '..', 'tools')); sys.path.insert(0, T)
import check_level_end as C
import gen_sfxset as G

FIX = os.environ.get('FIX', '1') != '0'
TAKES = ['fs_dwalkm2', 'fs_dwalks2', 'fs_jwalkm2', 'fs_jwalks2', 'fs_waterwade2']
TAB = 0x31b2c0
FIELDS = (('pri', 0x0c, '<b'), ('volume', 0x12, '<H'), ('fcat', 0x16, '<H'), ('pan', 0x18, '<f'), ('pitch_rnd', 0x1c, '<f'),
          ('volume_rnd', 0x20, '<f'), ('near', 0x24, '<f'), ('far', 0x28, '<f'))


def rows():
    """(name, LSW1 settings, settings of the built audio.cfg) for the generated table's sounds"""
    l1 = G.table(os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw1', 'audio', 'audio.cfg'))
    built = G.table(os.path.join(C.ROOT, 'work', 'lsw1_levels', 'build', 'lsw1', 'files', 'audio', 'audio.cfg'))
    h = open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'gen', 'l1_sfxset.h')).read()
    names = re.findall(r'\{ "([^"]+)",', h)
    return [(n, l1[n.lower()][1], built[n.lower()][1]) for n in names]


def archive_check():
    sys.path.insert(0, os.path.join(C.ROOT, 'LSW1-PSP', 'tools')); from ttdat import TTDat
    d = TTDat(os.path.join(C.lt.GAME, 'PSP_GAME', 'USRDIR', 'pspdat.dat'))
    bad = []
    for n in TAKES:
        k = next((p for p in d.files if p.endswith('/%s.vag' % n) and p.startswith('audio/_soundfx/')), None)
        if not k: bad.append('%s not in the archive' % n); continue
        l1 = open(os.path.join(C.ROOT, 'LSW1-PSP', 'work', 'lsw1', *k.split('/')), 'rb').read()
        got = d.read(k); ok = got[0x30:] == l1[0x30:]
        print('archive %s: %s' % (k, "LSW1's take" if ok else "LSW2's file"), flush=True)
        if not ok and FIX: bad.append('%s: not LSW1\'s recording' % k)
    return bad


def read_row(f, sid):
    raw = f.read(TAB + 0x08804000 + sid * 0x40, 0x40)
    return {k: struct.unpack_from(fmt, raw, o)[0] for k, o, fmt in FIELDS}


def same(got, want):
    for k, _, fmt in FIELDS:
        a, b = got[k], want[k]
        if fmt == '<f':
            if abs(a - b) > 1e-4: return k
        elif a != b: return k
    return None


def main():
    R = rows(); print('table: %d sounds' % len(R), flush=True)
    bad = archive_check()
    lt = C.lt; f = C.start(); U = f.read_u32
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
    G_ = lambda a: a + 0x08804000
    if not FIX: f.write_u32(G_(S['lsw1_sfxset_on']), 0)
    # sample ids: the names' records (name pointer at +0); scan the table once
    ids = {}
    for sid in range(1000):
        p = U(G_(TAB) + sid * 0x40)
        if not 0x08800000 <= p < 0x0a000000: continue
        ids.setdefault(f.read(p, 32).split(b'\0')[0].decode('latin-1').lower(), sid)
    for area in ('diner', 199, 252, 54):
        lsw1 = area != 54
        if area == 'diner':                      # the real way in: the Cantina's pause menu entry (as shop_pages.py)
            f.press('start'); f.wait_frames(50); idx = U(G_(S['lsw1_pd_index']))
            for _ in range(idx): f.press('down'); f.wait_frames(15)
            f.press('cross'); f.wait_frames(30)
            for k in range(1200):
                if lt.area(f) == lt.DINER and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
                f.wait_frames(5)
            else:
                bad.append('the Diner never loaded'); continue
            area = lt.DINER
        for k in range(900 if area != lt.DINER else 0):
            if k % 120 == 0:
                if area >= 197: f.write_u32(S['from_diner'] + 0x08804000, next(l['id'] for l in C.man['levels'] if area in l['areas']))
                f.write_u32(lt.NEXT_LEVEL, area)
            if lt.area(f) == area: break
            f.wait_frames(5)
        else:
            if area != lt.DINER: bad.append('area %d never loaded' % area); continue
        for k in range(12 if area != lt.DINER else 0):                      # from the Cantina an LSW1 chapter opens with its crawl (flag gp-0x63cc,
            if U(G_(0x25c49c)) != 1 and k > 1: break   # check_crawl.py): the area is not started until START skips it
            f.press('start'); f.wait_frames(30)
        for k in range(600):                     # started: a player and no area change pending
            if f.player() > 0x08800000 and U(lt.NEXT_LEVEL) == 0xffffffff: break
            f.wait_frames(5)
        f.wait_frames(30)
        st = U(G_(S['lsw1_sfxset_state'])); want_l1 = lsw1 and FIX
        n_ok = n_bad = 0; first = None
        for n, l1v, l2v in R:
            sid = ids.get(n.lower())
            if sid is None: bad.append('area %d: %s not in the sample table' % (area, n)); continue
            got = read_row(f, sid); k = same(got, l1v if want_l1 else l2v)
            if k: n_bad += 1; first = first or '%s %s=%s (LSW1 %s, built %s)' % (n, k, got[k], l1v[k], l2v[k])
            else: n_ok += 1
        mk = read_row(f, ids['mk-loop'])
        print('area %d: state %d, %d rows as %s, %d not%s; MK-Loop volume %d near %.1f far %.1f' % (
            area, st, n_ok, "LSW1's" if want_l1 else "LSW2's", n_bad, (' (first: %s)' % first) if first else '',
            mk['volume'], mk['near'], mk['far']), flush=True)
        if n_bad: bad.append('area %d: %d sounds without %s settings, first %s' % (area, n_bad, "LSW1's" if want_l1 else "LSW2's", first))
        if want_l1 and (mk['volume'], round(mk['near'], 3), round(mk['far'], 3)) != (16000, 2.0, 5.0):
            bad.append('area %d: MK-Loop is not LSW1\'s 16000 near 2 far 5' % area)
    print('RESULT %s %s' % ('PASS' if not bad else 'FAIL', '; '.join(bad[:6]) if bad else
          ("LSW1's sound settings in LSW1's areas, LSW2's in LSW2's" if FIX else "FIX=0: LSW2's settings everywhere")), flush=True)
    __import__('killmine').killmine()


if __name__ == '__main__':
    main()
