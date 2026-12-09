r"""AUDIT lsw1_pod.c:1408 (premise "no creature runs pod.scp / podstart.scp / sebulba.scp in the podrace areas").
DRAFT - not run.

Static result (AUDIT.md): the premise is wrong for PodRace_A. podrace_a.ai2 (LSW1 and the shipped copy, 7383 bytes)
holds one creature at 0x1c26: "Creature1", script "sebulba", type "SebulbasPod". sebulba.scp's start state Base is
`Kill`, `DontPush`, `Sebulba "distance=10"`. (B has no .ai2, C's is empty: the premise holds there.)
Whether the PSP spawns that creature and reaches the port's Sebulba command is what this run shows.

Memory only: PodRace_A (226), lap 1, 40 s from the end of the load. Blob `g_ai` (16 x 20 bytes: +0 creature) is
filled by ai_get(), which only SetPlayType / UseCurrentSpeed / FollowSpline / RaceOpponent / Sebulba call;
`g_ai_area` is the area it belongs to.
  PASS: g_ai stays empty (no creature ran one of the generic pod commands: they are parse-only, as the comment says)
  FAIL: an entry appears: prints the creature, its character *(*(cr+0xac)), type id +0xf22, dead flag +0x29b, and
        whether it is one of the race's own pods (R.pod[].chr). The commands then run in the game and their
        PSP fields matter (sock_ahead 0xeabb8, moveto 0xda018).
No presses, nothing written.
usage (from the project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod2_seb_creature.py"""
import os, sys, time, struct
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'tools'))
import check_level_end as C
lt = C.lt
TAG = 'lsw1_pod.c:1408'


def syms():
    return {l.split()[1]: int(l.split()[0], 16)
            for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}


def ok(p): return 0x08800000 <= p < 0x0a000000


def main():
    S = syms()
    for n in ('g_ai', 'g_ai_area', 'R'):
        if n not in S: return 'INCONCLUSIVE %s blob symbol %s missing' % (TAG, n)
    f = C.start(); aid = C.AREA['podrace_a']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_A did not load (area %d)' % (TAG, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish' % TAG
    t0 = time.time(); hit = None
    while time.time() - t0 < 40 and hit is None:
        if lt.area(f) != aid: return 'INCONCLUSIVE %s left PodRace_A after %.0f s (area %d)' % (TAG, time.time() - t0, lt.area(f))
        cur = f.read_u32(lt.CUR_AREA)
        if f.read_u32(S['g_ai_area']) == cur:
            blk = f.read(S['g_ai'], 16 * 20)
            for i in range(16):
                cr = struct.unpack('<I', blk[i * 20:i * 20 + 4])[0]
                if ok(cr): hit = (i, cr, blk[i * 20:i * 20 + 20]); break
        time.sleep(0.25)
    if hit is None:
        return 'PASS %s g_ai stayed empty for 40 s in PodRace_A: no creature ran a generic pod command' % TAG
    i, cr, rec = hit
    playtype, usecur, kill_end, clear_spl = struct.unpack('<4b', rec[4:8]); mult, dist, fire_t = struct.unpack('<3f', rec[8:20])
    pp = f.read_u32(cr + 0xac); c = f.read_u32(pp) if ok(pp) else 0
    info = 'creature %x' % cr
    if ok(c):
        typ = struct.unpack('<h', f.read(c + 0xf22, 2))[0]; dead = f.read(c + 0x29b, 1)[0]
        pods = [struct.unpack('<I', f.read(S['R'] + 0x20 + k * 0x9c + 0x90, 4))[0] for k in range(16)]
        info += ' char %x type %d dead %d race pod %s pos %s' % (c, typ, dead, c in pods,
                tuple(round(v, 1) for v in struct.unpack('<3f', f.read(c + 0x6c, 12))))
    return ('FAIL %s a creature runs a generic pod command in PodRace_A after %.1f s: g_ai[%d] %s playtype %d mult %.2f dist %.1f '
            'fire_t %.2f (playtype 1 + dist 10 = Sebulba / RaceOpponent)' % (TAG, time.time() - t0, i, info, playtype, mult, dist, fire_t))


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (TAG, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
