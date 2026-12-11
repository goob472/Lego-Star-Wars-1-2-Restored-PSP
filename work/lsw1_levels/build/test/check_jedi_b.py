"""Jedi_B phase check (memory only): print phase/state/objects; optional 'kill' sets each alive droid's hit points
(+0xf35) to 0 so the engine kills it (char +0xd90 on-death -> jb_on_dead). usage: check_jedi_b.py [secs] [kill]"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 40; kill = 'kill' in sys.argv
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
def kill(c):
    """real kill: lsw1_cmds.c passes l1_test_kill to the game's Kill-action primitive 0x1341b4(c, 2) next frame"""
    f.write_u32(S['l1_test_kill'], c)
    for _ in range(20):
        if not f.read_u32(S['l1_test_kill']): return
        time.sleep(0.05)
f = C.start(); aid = C.AREA['jedi_b']['id']; f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0))
t0 = time.time(); last = None; done = set()
while time.time() - t0 < secs:
    ph = f.read_u32(S['jb_phase']) & 0xffff; st = f.read_u32(S['jb_state']) & 0xffff; n = f.read_u32(S['jb_n'])
    objs = [(f.read_u32(S['jb_o'] + 16 * i), f.read_u32(S['jb_o'] + 16 * i + 12) & 0xff) for i in range(min(n, 8))]
    line = 'phase %d state %d n %d st %s area %d next %x' % (ph, st, n, [o[1] for o in objs], lt.area(f), f.read_u32(lt.NEXT_LEVEL))
    vp = [f.read_u32(S[k]) for k in ('jb_v_phase', 'jb_v_done', 'jb_v_left')]
    line += ' vars %s' % [round(f.read_f32(v + 0x28), 2) if v else None for v in vp]
    if not last:
        v0 = vp[0]; blk = f.read(v0 - 0x300, 0x600)
        import re
        print('   var names', [(hex(v0 - 0x300 + m.start()), m.group().decode()) for m in re.finditer(rb'[A-Za-z_][A-Za-z0-9_]{3,}', blk)][:60])
    if line != last: print('t=%3d %s' % (time.time() - t0, line), flush=True); last = line
    if kill:
        for c, s in objs:
            if s == 2 and c > 0x08800000: kill(c)
        if 4 <= ph <= 6:   # objectives come from the generic battle: kill every live baddie (team bit 0), not Jango
            base = f.read_u32(C.CHARS); nc = f.read_u32(C.NCHARS)
            for k in range(min(nc, 64)):
                c = base + k * C.CSTRIDE
                if f.read_u32(c + 0x20c) & 1 and f.read_u32(c + 0x208) & 1 and (f.read_u32(c + 0xf20) >> 16) & 0xffff != 54                         and not f.read(c + 0x29b, 1)[0]:
                    kill(c)
            kd = f.read(S['jb_killed'], 6); print('     killed', list(kd), flush=True) if int(time.time() - t0) % 5 == 0 else None
        if 1 <= ph <= 3 and st == 1 and objs and all(o[1] == 3 for o in objs) and ('p%d' % ph) not in done:
            done.add('p%d' % ph); print('     force', C.set_special_done(f, 'pillar%d_01blow' % ph), flush=True)
        if ph == 7:   # jango.scp Base runs SetBoss + SetHitPoints 10 after the spawn: wait for the boss bit, re-apply
            r = C.boss_beaten(f, 54)
            if '-> 01' in r and r.split('+0xdcc ')[1][:2] == '01' and 'jango' not in done: done.add('jango'); print('     jango', r, flush=True)
    if lt.area(f) != aid: break
    if int(time.time() - t0) % 60 == 0:
        rs = [f.read_u32(S['jb_resc'] + 4 * i) for i in range(3)]
        print('     resc', ['%x' % r for r in rs])
    time.sleep(1)
__import__('killmine').killmine()
