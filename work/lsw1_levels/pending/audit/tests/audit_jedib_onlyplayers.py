r"""AUDIT lsw1_jedib.c:378  C_FLDCC(c) |= 0x08000000 assumed to be LSW1 char +0xf00 |= 0x8000000 (bit 27).
DRAFT - memory only, no presses. Not run yet.

Static result (WRONG): LSW1 bit 27 is read only by the AI target picker 0x2b86a8 ("attacker has bit 27 and the
candidate is neither player -> add the candidate to the attacker's ignore mask +0x638"). The PSP twin 0x1af190 does the
same test with attacker +0xdcc & 0x00100000 and writes the ignore mask +0xda0/+0xda4. PSP +0xdcc & 0x08000000 is the
script action PrefersPlayers (0x1c4908; LSW1 PrefersPlayers 0x2cd4c0 = +0xf00 bit 33).
Runtime cross-check: Jedi_B, phase 1-3, for every live objective droid (blob jb_o[i], 16 B: chr, loc, type, st):
  step 1 read +0xdcc: bit 0x00100000 set -> the port already uses the right bit (PASS).
  step 2 (only if clear) experiment: record the ignore mask (+0xda0, +0xda4), set +0xdcc |= 0x00100000, wait 6 s, read
         the mask again. New mask bits appear (the bob Jedi / other non-player chars are now ignored) -> FAIL: the
         players-only bit is 0x00100000, fix line 378. No new bits on any droid -> INCONCLUSIVE.
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_jedib_onlyplayers.py"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
M = 'lsw1_jedib.c:378'
ONLY_PLAYERS, PREFERS_PLAYERS = 0x00100000, 0x08000000


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def droids(f, S):
    n = f.read_u32(S['jb_n']); out = []
    for i in range(min(n, 8)):
        c = f.read_u32(S['jb_o'] + 16 * i); st = f.read_u32(S['jb_o'] + 16 * i + 12) & 0xff
        if st == 2 and 0x08800000 < c < 0x0a000000 and f.read_u32(c + 0x20c) & 1 and not f.read(c + 0x29b, 1)[0]: out.append(c)
    return out


def mask(f, c):
    return f.read_u32(c + 0xda0) | (f.read_u32(c + 0xda4) << 32)


def main():
    S = syms()
    for k in ('jb_o', 'jb_n', 'jb_phase'):
        if k not in S: return 'INCONCLUSIVE %s blob symbol %s missing' % (M, k)
    f = C.start(); aid = C.AREA['jedi_b']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s Jedi_B did not load (area %d)' % (M, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish in 120 s' % M
    t0 = time.time(); ds = []
    while time.time() - t0 < 90:                       # phase 1 starts by itself (state 0 -> 1 after 3 s)
        ph = f.read_u32(S['jb_phase']) & 0xffff
        if 1 <= ph <= 3:
            ds = droids(f, S)
            if ds: break
        time.sleep(0.5)
    if not ds: return 'INCONCLUSIVE %s no live phase 1-3 objective droid within 90 s (phase %d)' % (M, f.read_u32(S['jb_phase']) & 0xffff)
    time.sleep(3)
    ds = droids(f, S)
    if not ds: return 'INCONCLUSIVE %s objective droids died before the read' % M
    fl = [f.read_u32(c + 0xdcc) for c in ds]
    info = 'droids %d +0xdcc %s' % (len(ds), ['%08x' % v for v in fl])
    if all(v & ONLY_PLAYERS for v in fl): return 'PASS %s players-only bit 0x00100000 is set on every objective droid: %s' % (M, info)
    before = [mask(f, c) for c in ds]
    for c in ds: f.write_u32(c + 0xdcc, f.read_u32(c + 0xdcc) | ONLY_PLAYERS)
    gained = [0] * len(ds); t0 = time.time()
    while time.time() - t0 < 6:
        for i, c in enumerate(ds):
            if f.read_u32(c + 0x20c) & 1 and not f.read(c + 0x29b, 1)[0]: gained[i] |= mask(f, c) & ~before[i]
        time.sleep(0.1)
    if lt.area(f) != aid: return 'INCONCLUSIVE %s area changed during the experiment (now %d)' % (M, lt.area(f))
    info += ' PrefersPlayers(0x08000000) set on %d; ignore mask before %s new bits after setting 0x00100000 %s' % (
        sum(1 for v in fl if v & PREFERS_PLAYERS), ['%x' % m for m in before], ['%x' % g for g in gained])
    if any(gained): return 'FAIL %s the players-only bit is +0xdcc 0x00100000, not 0x08000000 (line 378 sets PrefersPlayers): %s' % (M, info)
    return 'INCONCLUSIVE %s setting 0x00100000 added no ignore-mask bits in 6 s (no non-player candidate in range?): %s' % (M, info)


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (M, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
