"""Issue #150: an animated part gets a depth rank only from a contact that can be seen. PASS/FAIL, no emulator.

A rank (gen_disp.depth_layers) draws a part some depth steps nearer in every pose. Retake_D's portcullis gate1 had one
for faces hidden inside its arch; raised into the wall above, 4.6 mm behind the wall's face, it was drawn over the wall.
Checks, on scenes converted in memory:
  Retake_D: gate1 has no rank, like its twin gate2; the steps that lie visibly on a surface (step_a8, step_b10) keep theirs;
  Jedi_B: no switch lamp is ranked below the plate it sits on, which would then hide it (rank 0 / 3 when only the lamp's
          half of the pair was left out);
  Negotiations_A: every droid panel icon still has a layer (issue #24), Rescue_B's targets theirs (issue #101).
usage: python check_anim_ranks_150.py [control]     control: the rule off (GEN_VIEW_CONTACT=0), must FAIL"""
import contextlib, glob, io, os, struct, sys
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
os.environ['GEN_VIEW_CONTACT'] = '0' if 'control' in sys.argv else '1'
import gen_disp, nu20

BAD = 0


def ranks(scene):
    """special name -> its parts' ranks; under '#n' those of instance n"""
    g = glob.glob(os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels', '**', scene, scene + '.gsc'), recursive=True)[0]
    gb = open(g, 'rb').read(); c = {t: (q, s) for t, q, s in nu20.chunks(gb)[0]}; cap = []
    orig = gen_disp.depth_layers

    def spy(insts, parts, draws, mats, *alike):
        r = orig(insts, parts, draws, mats, *alike); cap.append([(p['obj'], p.get('xrank', 0)) for p in parts]); return r
    gen_disp.depth_layers = spy
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            gen_disp.gen(gb, scene + '.gsc', keep_names=gen_disp.force_names(g) | gen_disp.obstacle_names(g), src_path=g)
    finally: gen_disp.depth_layers = orig
    parts = cap[-1]; sp, nt = c['SPEC'][0], c['NTBL'][0]; out = {}
    for k in range(struct.unpack_from('<I', gb, sp + 8)[0]):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + k * 80 + 64)
        o = struct.unpack_from('<I', gb, c['INST'][0] + 16 + inst * 80 + 64)[0] & 0xffff
        out[gb[nt + 12 + no:gb.index(b'\0', nt + 12 + no)].decode('latin-1')] = [r for ob, r in parts if ob == o]
    ip = c['INST'][0]
    for i in range(struct.unpack_from('<I', gb, ip + 8)[0]):
        out['#%d' % i] = [r for ob, r in parts if ob == struct.unpack_from('<I', gb, ip + 16 + i * 80 + 64)[0] & 0xffff]
    return out


def check(what, good, got):
    global BAD
    BAD += not good; print('%-52s %s %s' % (what, 'ok' if good else 'WRONG', got))


R = ranks('retake_d')
check('Retake_D gate1 has no rank', R['gate1'] and not any(R['gate1']), R['gate1'])
check('Retake_D gate2 (its twin) has none either', R['gate2'] and not any(R['gate2']), R['gate2'])
for n in ('step_a8', 'step_b10'): check('Retake_D %s keeps its rank' % n, any(R[n]), R[n])
R = ranks('jedi_b')
for n, plate in (('green_light_on2', '#340'), ('green_light_on2b', '#340'), ('red_light_on2', '#340'), ('red_light_on1', '#338')):
    check('Jedi_B %s not below its plate' % n, R[n] and R[plate] and min(R[n]) >= max(R[plate]), (R[n], R[plate]))
R = ranks('negotiations_a')
for n in ('tc14_pic1', 'tc14_pic2', 'tc14_pic3', 'tc14_pic4', 'r2_pic1'): check('Negotiations_A %s has a layer' % n, R[n] and all(R[n]), R[n])
R = ranks('rescue_b')
check('Rescue_B target_a1 has its layers', max(R['target_a1']) == 3, R['target_a1'])
print('RESULT: %s' % ('FAIL (%d)' % BAD if BAD else 'PASS')); sys.exit(1 if BAD else 0)
