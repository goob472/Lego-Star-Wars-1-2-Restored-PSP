r"""AUDIT lsw1_pod.c:1398 (rival pods: LSW1 +0xf00 bit 52 has no PSP twin; the port skips 0x102650 for them through
the 0x13ab1c / 0x13af24 wraps and pod_put rewrites position / velocity every frame). DRAFT - not run.

Static result (AUDIT.md): confirmed that PSP 0x102650 / 0x1031e4 hold no twin of the two LSW1 bit-52 tests
(0x22b868 line 61, 0x22c6f8 dead branch). What only a run can show is that nothing else on the PSP moves a rival
after pod_put (collision 0x1031e4 still runs for them, as LSW1's 0x22c6f8 does).

Memory only: PodRace_B (224), lap 1, after the countdown, 15 s. Blob `R`: +0 countdown, pods at +0x20, 16 x 0x9c:
+0x30 pos, +0x60 last frame step, +0x90 chr, +0x94 active. For every active slot the slot and its character are read
in one pipelined request: d = |chr+0x6c - slot.pos|. A read can fall one or two frames apart, so the limit is
2.5 x |last step| + 0.05.
  PASS: every slot has >= 80 % of its samples inside the limit (the char sits where the race code put it)
  FAIL: a slot's median d is over the limit (the engine moves the pod after pod_put: a twin of bit 52 is needed)
No presses, nothing written.
usage (from the project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_pod2_rivalput.py"""
import base64, os, sys, time, struct
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'work', 'lsw1_levels', 'tools'))
import check_level_end as C
lt = C.lt
TAG = 'lsw1_pod.c:1398'
SLOT, NPOD = 0x9c, 16


def syms():
    return {l.split()[1]: int(l.split()[0], 16)
            for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}


def read2(f, a, na, b, nb):
    r = f.call_many([('memory.read', dict(address=f.va(a), size=na)), ('memory.read', dict(address=f.va(b), size=nb))])
    return base64.b64decode(r[0]['base64']), base64.b64decode(r[1]['base64'])


def main():
    S = syms()
    if 'R' not in S: return 'INCONCLUSIVE %s blob symbol R missing' % TAG
    f = C.start(); aid = C.AREA['podrace_b']['id']
    f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return 'INCONCLUSIVE %s PodRace_B did not load (area %d)' % (TAG, lt.area(f))
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    if f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: return 'INCONCLUSIVE %s load did not finish' % TAG
    t0 = time.time(); go = False
    while time.time() - t0 < 90:
        cd, el = struct.unpack('<2f', f.read(S['R'], 8))
        if cd <= 0.0 and el > 0.5: go = True; break
        time.sleep(0.5)
    if not go: return 'INCONCLUSIVE %s countdown did not end in 90 s (countdown %.2f elapsed %.2f)' % (TAG, cd, el)
    res = {}; t0 = time.time()
    while time.time() - t0 < 15:
        if lt.area(f) != aid: break
        for i in range(NPOD):
            a = S['R'] + 0x20 + i * SLOT
            chr_, active = struct.unpack('<2I', f.read(a + 0x90, 8))
            if not active or chr_ < 0x08800000: continue
            sl, ch = read2(f, a, SLOT, chr_ + 0x6c, 12)
            if struct.unpack('<2I', sl[0x90:0x98]) != (chr_, active): continue        # slot changed in between
            p = struct.unpack('<3f', sl[0x30:0x3c]); st = struct.unpack('<3f', sl[0x60:0x6c]); q = struct.unpack('<3f', ch)
            d = sum((p[k] - q[k]) ** 2 for k in range(3)) ** 0.5; lim = 2.5 * sum(x * x for x in st) ** 0.5 + 0.05
            res.setdefault(i, []).append((d, lim))
        time.sleep(0.05)
    if not res: return 'INCONCLUSIVE %s no active rival slot in 15 s (CreatePod did not run or no models)' % TAG
    bad = []; weak = []; note = []
    for i, v in sorted(res.items()):
        if len(v) < 10: weak.append(i); continue
        inside = sum(1 for d, lim in v if d <= lim) / float(len(v))
        ds = sorted(d for d, _ in v); med = ds[len(ds) // 2]; medlim = sorted(l for _, l in v)[len(v) // 2]
        note.append('slot %d n %d inside %.0f%% median d %.3f (limit %.3f) max %.3f' % (i, len(v), inside * 100, med, medlim, ds[-1]))
        if med > medlim: bad.append(i)
        elif inside < 0.8: weak.append(i)
    if bad: return 'FAIL %s rival char is not where the race code put it, slots %s: %s' % (TAG, bad, '; '.join(note))
    if weak or not note: return 'INCONCLUSIVE %s slots %s had too few / too scattered samples: %s' % (TAG, weak, '; '.join(note))
    return 'PASS %s %d rival slots follow R.pod[].pos: %s' % (TAG, len(note), '; '.join(note))


if __name__ == '__main__':
    try: line = main()
    except Exception as e: line = 'INCONCLUSIVE %s exception (emulator hung?): %s' % (TAG, str(e)[:160])
    print(line, flush=True)
    os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')
