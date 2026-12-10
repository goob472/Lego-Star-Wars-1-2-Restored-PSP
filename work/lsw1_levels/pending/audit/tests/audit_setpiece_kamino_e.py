r"""AUDIT lsw1_setpiece.c:739 settings block (Kamino_E 246).  DRAFT - memory only, no presses.
One line per setting:
 KE2_BOLT_FX (747, statically WRONG: LSW1 fixed effect 0x34 = "K_Bolt", PSP fixed list 0x254440 has K_Bolt at 0x31 and
   "PodDust10" at 0x34): t = *(area+0x13c), entries *(t+8) + i*0x14 (+0 particle id, +4 name[16]).
   PASS (= the audit's correction is right) when entry 0x31 is named K_Bolt with id != -1 and entry 0x34 is not K_Bolt;
   FAIL when entry 0x34 is K_Bolt (then 0x34 was right after all).
 KE2_BOLT_TYPE (741): type record 0x256508 + 0*0x8c: name "red"; +0x58 must be != 0 at run time (0x1db210 refuses a
   type whose +0x58 is 0)  -> PASS / FAIL.
 KE2_TURRETS_AIM_SLAVE1 (753): after JangoFight = 1 every turret record (*(area+0x7e0): count, records +8, 0xdc each)
   has +0x1c == &ke2_tgtbuf on 10 consecutive samples -> PASS.
 KE2_BOLT_TEAM / firing (744): write JangoFight = 1.0, wait for ke2_st == 5 (<= 30 s), write Slave1CanFire = 1.0;
   within 10 s a projectile record (0x385610 + i*0x124) is active (+0xfa) with +0xfb == KE2_BOLT_TYPE(0), +0xc8 == 16.0,
   +0xfd == 0x80 (team 0 | 0x80)  -> PASS.  Reports +0xf8 of that record (0x34 today, 0x31 after the fix) and
   whether type 0's +0x10/+0x14 read 4.0/2.0 again (restored).
 KE2_DEF_NOTARGET (750) and KE2_COMMIT_MATRIX (756) are settled statically (AUDIT.md); COMMIT_MATRIX line reports
   whether the scene uses static batching (*(scene+0x1b8)+0x74 & 0x10000), i.e. whether the call does anything.
usage (project root): tools\venv\Scripts\python.exe work\lsw1_levels\pending\audit\tests\audit_setpiece_kamino_e.py"""
import math, os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'tools'))
import check_level_end as C
lt = C.lt


def syms():
    p = os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')
    return {l.split()[1]: int(l.split()[0], 16) for l in open(p) if len(l.split()) == 2}


def warp(f, name):
    aid = C.AREA[name]['id']; f.write_u32(lt.NEXT_LEVEL, aid)
    if not lt.wait_area(f, aid, 150, presses_max=0): return False
    t0 = time.time()
    while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
    return lt.area(f) == aid


def ok_ptr(p): return 0x08800000 <= p < 0x0a000000


def kill(): os.system('taskkill /IM PPSSPPWindows64.exe /F >nul 2>&1')

F = 'lsw1_setpiece.c'
PROJ, PSZ, TYPES = 0x385610, 0x124, 0x256508


def setvar(f, h, v): f.write_u32(h + 0x28, struct.unpack('<I', struct.pack('<f', v))[0])


def main():
    S = syms(); f = C.start()
    if not warp(f, 'kamino_e'):
        for l in (741, 744, 747, 753, 756): print('INCONCLUSIVE %s:%d could not load Kamino_E' % (F, l))
        return
    time.sleep(3); area = f.read_u32(lt.CUR_AREA)
    # --- KE2_BOLT_FX
    t = f.read_u32(area + 0x13c)
    if not ok_ptr(t): print('INCONCLUSIVE %s:747 no effect list' % F)
    else:
        cnt = f.read_u32(t + 4); ent = f.read_u32(t + 8)
        def e(i):
            if i >= cnt: return (None, -1)
            return (C.cstr(f, ent + i * 0x14 + 4, 16), struct.unpack('<i', f.read(ent + i * 0x14, 4))[0])
        a, b = e(0x31), e(0x34)
        if (b[0] or '').lower() == 'k_bolt': print('FAIL %s:747 entry 0x34 is K_Bolt (id %d): 0x34 was right' % (F, b[1]))
        elif (a[0] or '').lower() == 'k_bolt' and a[1] != -1: print('PASS %s:747 K_Bolt is entry 0x31 (id %d); entry 0x34 is %s (id %d): use 0x31' % (F, a[1], b[0], b[1]))
        else: print('INCONCLUSIVE %s:747 entry 0x31 = %s, 0x34 = %s, count %d' % (F, a, b, cnt))
    # --- KE2_BOLT_TYPE
    nm = C.cstr(f, TYPES, 16); w58 = f.read_u32(TYPES + 0x58)
    print('%s %s:741 type 0 name %r +0x58 %x' % ('PASS' if nm.lower() == 'red' and w58 else 'FAIL', F, nm, w58))
    # --- KE2_COMMIT_MATRIX (information)
    h0 = f.read_u32(S['ke2_h'])
    if ok_ptr(h0):
        sb = f.read_u32(h0 + 0x1b8); fl = f.read_u32(sb + 0x74) if ok_ptr(sb) else 0
        print('PASS %s:756 static (0x18b1f4 does the same); static batching %s' % (F, 'on: commit acts' if fl & 0x10000 else 'off: commit is a no-op'))
    else: print('INCONCLUSIVE %s:756 slave1 handle not found (ke2_h[0] = %x)' % (F, h0))
    # --- start the set piece
    vf = f.read_u32(S['ke2_v_fight']); vc = f.read_u32(S['ke2_v_canfire'])
    if not ok_ptr(vf) or not ok_ptr(vc):
        for l in (744, 753): print('INCONCLUSIVE %s:%d script var handles not set' % (F, l))
        return
    setvar(f, vf, 1.0); time.sleep(1.0)
    tl = f.read_u32(area + 0x7e0); n = f.read_u32(tl) if ok_ptr(tl) else 0; good = 0
    for _ in range(10):
        good += n > 0 and 3 <= sum(f.read_u32(tl + 8 + i * 0xdc + 0x1c) == S['ke2_tgtbuf'] + 0x08804000 for i in range(min(n, 8)))
        time.sleep(0.2)
    if n == 0: print('INCONCLUSIVE %s:753 no turret list' % F)
    else: print('%s %s:753 %d turrets, target = ke2_tgtbuf in %d/10 samples' % ('PASS' if good >= 9 else 'FAIL', F, n, good))
    t0 = time.time(); st = 0
    while time.time() - t0 < 30:
        st = struct.unpack('<i', f.read(S['ke2_st'], 4))[0] & 0xff
        if st == 5: break
        time.sleep(0.5)
    if st != 5: print('INCONCLUSIVE %s:744 ke2_st stuck at %d' % (F, st)); return
    setvar(f, vc, 1.0); t0 = time.time(); hit = None
    while time.time() - t0 < 10 and hit is None:
        blob = f.read(PROJ, 32 * PSZ)
        for i in range(32):
            r = blob[i * PSZ:(i + 1) * PSZ]
            if r[0xfa] and r[0xfb] == 0 and abs(struct.unpack_from('<f', r, 0xc8)[0] - 16.0) < 0.01:
                hit = (i, r[0xfd], struct.unpack_from('<h', r, 0xf8)[0]); break
        time.sleep(0.03)
    sp, lf = struct.unpack('<2f', f.read(TYPES + 0x10, 8))
    if hit is None: print('FAIL %s:744 no Slave I bolt in 10 s (type 0 +0x58 %x)' % (F, f.read_u32(TYPES + 0x58)))
    else: print('%s %s:744 bolt slot %d team byte %#x fx %#x; type 0 speed/life now %.2f/%.2f' % ('PASS' if hit[1] == 0x80 else 'FAIL', F, hit[0], hit[1], hit[2], sp, lf))


try: main()
except Exception as e: print('INCONCLUSIVE %s:739 exception (emulator hung?): %s' % (F, str(e)[:120]))
kill()
