"""Podrace lap port check (memory only): PodRace_A with lap 1 must keep its doors to PodRace_B (224); with lap 3
(our pr_lap) its doors to B must lead to PodRace_Outro1 (227) (free play: PodRace_Status 229).
Then fire the real door transition by setting NEXT_LEVEL? No - we only check the retarget, the engine's door
handler (0x125d3c) reads door +0x80 directly."""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
sym = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
def doors(f):
    area = f.read_u32(lt.CUR_AREA); d = f.read_u32(area + 0x1c0); n = f.read_u32(area + 0x1c4)
    return [(C.cstr(f, d + i * 0xa0, 32), (f.read_u32(d + i * 0xa0 + 0x80) & 0xffff)) for i in range(min(n, 40))]
ok = True
for fp, lap, want in [x for x in ((0, 1, 224), (0, 3, 227), (1, 3, 229)) if len(sys.argv) < 2 or x[0] == int(sys.argv[1])]:
    f = C.start()
    f.write_u32(sym['pr_lap'], lap)
    aid = C.AREA['podrace_a']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): print('fp', fp, 'lap', lap, 'PRECONDITION FAILED'); ok = False; continue
    f.wait_frames(60)
    if fp:   # free play is set after the load (before the warp the loader spins): undo the story retarget, run it again
        area = f.read_u32(lt.CUR_AREA); d = f.read_u32(area + 0x1c0); n = f.read_u32(area + 0x1c4)
        for i in range(min(n, 40)):
            w = f.read_u32(d + i * 0xa0 + 0x80)
            if w & 0xffff == 227: f.write_u32(d + i * 0xa0 + 0x80, (w & 0xffff0000) | 224)
        f.write_u32(C.FREEPLAY, 1); f.write(sym['pr_retargeted'], bytes(1)); f.wait_frames(30)
    ds = doors(f); tg = [t for n, t in ds if t in (224, 227, 229)]
    r = bool(tg) and all(t == want for t in tg)
    print('fp', fp, 'lap', lap, 'doors', ds, '->', 'PASS' if r else 'FAIL'); ok &= r
__import__('killmine').killmine()
print('RESULT:', 'PASS' if ok else 'FAIL')
