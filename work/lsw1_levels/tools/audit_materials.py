"""Material / render-state audit of the LSW1 PS2 -> PSP scene conversion (ms00.convert + gen_disp mesh rules).

For every LSW1 .gsc (138 scenes) and every MS00 material, compare
  PS2 truth  the GS state LSW1 builds for the record (SLUS_210.83 numtl.c FUN_00141dc8 / FUN_00143870 / FUN_0011cd30,
             decoded in ms00.ps2_state), applied to the alpha the material really produces: vertex alpha of the parts
             that use it (geom/emit decode of OBJ0) x texel alpha of its texture (tst0.texel_alphas), PS2 scale
             (As = At * Af >> 7, 0x80 = 1.0);
  PSP state  the GE state LSW2's BOOT FUN_00037430 builds from the converted 724-byte record (ms00.psp_state), plus the
             vertex format gen_disp gives the parts (lit 0x1a2 without colour for all-black prelight, float UVs for
             texture-matrix materials, normals for env-mapped ones);
twice: BEFORE (MS_MATFIX=0 byte copy + the old gen_disp rules: GEN_OPAQUE_A=0x60, no env normals, scaled UVs, only
all-alpha-0 helper parts dropped) and AFTER (the current converter). A material is listed when any kind below differs.

Kinds (visible effect on PSP vs LSW1 PS2):
  alpha-discard     PSP alpha test drops pixels the PS2 draws (PS2 AFAIL FB_ONLY/RGB_ONLY has no PSP equivalent)
  never-drawn       PS2 draws nothing (alpha test NEVER/KEEP) but the PSP draws the parts
  zwrite-extra      PSP writes depth where PS2 does not (translucent pixels hide what is drawn behind them later)
  zwrite-missing    PS2 writes depth where the PSP does not
  zwrite-approx     part of the pixels pass the PS2 test: single-pass PSP can only pick one Z rule (majority)
  blend             different blend equation (exact remap or nearest PSP equation, see ms00)
  (light-dyn, cull: proven equal, not audited - the prelit VU program 0x312d40 never reads the light registers, and
   LSW1 never culls scene geometry (DAT_00340054 = 1 selects the no-cull prelit program; lit programs have no test))
  uv-matrix         texture-matrix material (0x1af != 0) whose mesh UVs are stored normalised (TEXSCALE ignored)
  env-normals       PSP env-mapped material (0x2c9 0x81/0x83) drawn from a mesh without normals
  overlay-missing   base material linked (PS2 0x168) to a second-pass material that the PSP DISP never draws
  prelit-format     PS2 prelit (light mode 2) material whose all-black parts are emitted without vertex colour and
                    the PSP colour/alpha then differs from the PS2 (black x texture, vertex alpha): bit 18 clear
                    (PSP uses the material colour) or vertex alpha != material alpha

usage (cwd anywhere):  python -I audit_materials.py [--only name,name] [--no-mesh] [--list] [--out FILE]
Single process, read-only (no files written except --out).
"""
import os, sys, struct, glob, collections, io, contextlib, argparse, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
L1 = os.path.join(ROOT, 'LSW1-PSP')
sys.path.insert(0, os.path.join(L1, 'tools'))
import ms00, tst0, geom, emit               # noqa: E402
from nu20 import chunks                     # noqa: E402

SRC = os.path.join(L1, 'work', 'lsw1', 'levels')
_GSRC = open(os.path.join(L1, 'tools', 'gen_disp.py')).read()
GEN_RULES = dict(never="mats[mi].get('never')" in _GSRC, uvmtx="M.get('uvmtx')" in _GSRC,
                 env="g[0x1c5] in (0x81, 0x83)" in _GSRC, overlay='MATFIX-OVERLAY' in _GSRC, split='MATFIX-SPLIT' in _GSRC,
                 fmt="M.get('fmt', 'lit')" in _GSRC, blend='MATFIX-BLEND' in _GSRC,
                 ovcopy='MATFIX-OVCOPY' in _GSRC, ovshare='MATFIX-OVSHARE' in _GSRC,
                 # PS2 gloss texgen (camera half-vector matrix, FUN_00163cc8) needs the BOOT hook l1gloss (src/hooks_gloss.txt)
                 tgen=os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'hooks_gloss.txt')))   # marker of an overlay-pass implementation   # the gen_disp MATFIX rules present in the converter
APPROX_MIN = float(os.environ.get('AUDIT_APPROX_MIN', '0.05'))   # ignore mixed materials off by <= 5% of texels
KINDS = ['alpha-discard', 'never-drawn', 'zwrite-extra', 'zwrite-missing', 'zwrite-approx', 'blend',
         'uv-matrix', 'env-normals', 'prelit-format', 'overlay-missing', 'overlay-texgen']


def psp_scale(x): return min(255, x * 2)


def psp_pass(func, a, ref):
    return ms00._passes(func, a, ref)


def scene_stats(gb, c, nmat, with_mesh):
    """per material: vertex alpha range (source data), all-black flag of its parts, texel alpha histogram"""
    tp, ts = c['TST0']
    try: ta = tst0.texel_alphas(gb[tp:tp + ts])
    except Exception: ta = []
    rgb = []   # brightest used texel channel per texture (blend 5 -> 1 is exact for black textures)
    for g in tst0.parse_ps2(gb[tp:tp + ts])[0]:
        d = tst0.decode_ps2(g)
        rgb.append(max(max(d['clut'][k][:3]) for k in set(d['idx'])) if d else 255)
    vr = {}; black = collections.defaultdict(lambda: [0, 0])   # mat -> [parts all-black, parts]
    if with_mesh:
        op, osz = c['OBJ0']
        with contextlib.redirect_stdout(io.StringIO()):
            objs = geom.ps2_objects(gb[op:op + osz], op)
        for ob in objs:
            for p in ob['parts']:
                mi = p['material'] if p['material'] < nmat else 0
                cols = [v[5] for s in emit.ps2_strips(p) for v in s]
                if not cols: continue
                al = [x[3] for x in cols]
                lo, hi = vr.get(mi, (999, -1)); vr[mi] = (min(lo, min(al)), max(hi, max(al)))
                black[mi][1] += 1
                if all(x[0] == 0 and x[1] == 0 and x[2] == 0 for x in cols): black[mi][0] += 1
    return vr, black, ta, rgb


def ps2_pixels(st, g):
    """-> list of (alpha PS2 scale, weight) the PS2 rasterises for this material (vertex min and max)"""
    v = st.get('v'); T = st.get('t') or {0x80: 1}
    if v is None: return []
    out = []
    for va in sorted(set(v)):
        for ta, n in T.items():
            out.append(((ta * va) >> 7, n))
    return out


def judge(g, conv, st, black, before, ltype=None):
    """kinds for one material. g = PS2 record, conv = converted PSP record, st = alpha stats (ms00 format)"""
    P = ms00.ps2_state(g); Q = ms00.psp_state(conv)
    kinds = []
    pix = ps2_pixels(st, g)
    vis = [(a, n) for a, n in pix if a > 0]
    # what the PS2 draws / writes Z for
    if P['ate']:
        f, r, af = P['atst'], P['aref'], P['afail']
        ps2_draw = [(a, n, psp_pass(f, a, r) or af in ('FB_ONLY', 'RGB_ONLY')) for a, n in vis]
        ps2_z = [(a, n, psp_pass(f, a, r) and P['zwrite']) for a, n in vis]
        nothing = f == 'NEVER' and af in ('KEEP', 'ZB_ONLY')
    else:
        ps2_draw = [(a, n, True) for a, n in vis]; ps2_z = [(a, n, P['zwrite']) for a, n in vis]; nothing = False
    # what the PSP draws (alpha on the PSP scale; old converter forced alpha >= 0x60 to opaque)
    def pspa(a):
        if before and 0x60 <= a < 0x80: a = 0x80
        return psp_scale(a)
    if Q['ate']:
        psp_draw = [(a, n, psp_pass(Q['atst'], pspa(a), Q['aref'])) for a, n in vis]
    else:
        psp_draw = [(a, n, True) for a, n in vis]
    dropped = black[1] == 0   # no parts at all
    if not before and nothing and GEN_RULES['never']: dropped = True  # gen_disp MATFIX drop
    if before and nothing and not P['tex'] and P['blend'] != 'opaque' and st.get('v') == (0, 0): dropped = True  # old rule
    if nothing and not dropped:
        kinds.append('never-drawn')
    elif not nothing and not (not before and st.get('split')):   # split A+B = the PS2 result by construction
        lost = sum(n for (a, n, d1), (_, _, d2) in zip(ps2_draw, psp_draw) if d1 and not d2 and psp_scale(a) > 4)
        if lost: kinds.append('alpha-discard')
        if P['ate'] and P['afail'] in ('FB_ONLY', 'RGB_ONLY'):
            cls, frac = ms00.alpha_class(st, P['atst'], P['aref'])
            if cls == 'none' and Q['zwrite']: kinds.append('zwrite-extra')
            elif cls == 'all' and not Q['zwrite']: kinds.append('zwrite-missing')
            elif cls == 'mixed':
                # share of the visible texels whose PS2 depth write differs from the single PSP rule
                off = (1 - frac) if Q['zwrite'] else frac
                if off > APPROX_MIN: kinds.append('zwrite-approx')
        elif P['zwrite'] != Q['zwrite']:
            kinds.append('zwrite-extra' if Q['zwrite'] else 'zwrite-missing')
    same = (P['blend'] == 'Cs' and Q['blend'] == 'opaque') or         (P['blend'] == 'Cd*(1-As)' and Q['blend'] == 'Cs*As+Cd*(1-As)' and P['tex'] and st.get('rgb', 255) <= 8)
    link = struct.unpack_from('<I', g, 0x168)[0]
    if not before and GEN_RULES['blend'] and not (link and GEN_RULES['overlay']):
        # gen_disp matfix_blend_cmds: exact GE equation in the mesh list for PS2 nibbles 3/5, and 4 when the mesh keeps
        # vertex colour (not the engine-lit black-prelight format)
        nib = struct.unpack_from('<I', g, 0x16c)[0] & 0xf
        lit_fmt = black[0] and (P['light'] != 2)
        if nib in (3, 5) or (nib == 4 and not lit_fmt): same = True
    if P['blend'] != Q['blend'] and not same:
        kinds.append('blend')
    if Q['uvanim'] and (before or not GEN_RULES['uvmtx']): kinds.append('uv-matrix')
    # before: blend-2 parts took the GEN_GLASS path (8888 colour, no normals), other non-black parts 0x19e (no normals)
    if Q['env'] and black[1] and (before or not GEN_RULES['env']) and (black[0] < black[1] or P['blend'] == 'Cs*As+Cd'):
        kinds.append('env-normals')
    # overlay bases: forced to the lit format while the overlay shared their mesh; with MATFIX-OVCOPY the overlay has
    # its own mesh and the base keeps its own (prelit) format
    nocol = black[0] and (before or not GEN_RULES['fmt'] or (link and GEN_RULES['overlay'] and not GEN_RULES['ovcopy']))
    if P['light'] == 2 and nocol and st.get('v'):
        ma = int(P['alpha'] * 128); vmin, vmax = st['v']
        b18 = (struct.unpack_from('<I', g, 0x16c)[0] >> 18) & 1
        if not b18 or (P['abe'] and (vmin < ma - 1 or vmax > ma + 1)): kinds.append('prelit-format')
    # PS2 0x168 = 1-based link to a second material (LSW1: 318 links, all to 0x1c5 0x81 gloss/env materials that no
    # part uses). TT's own PSP scenes draw the base meshes again under the linked material (same mesh pointers in its
    # block); gen_disp only draws parts under their own material, so the second pass is missing.
    # gen_disp draws the second pass only for links to 0x1c5 0x81/0x83 (gloss) materials; ltype = linked 0x1c5
    if link and black[1] and (before or not GEN_RULES['overlay'] or (ltype not in (0x81, 0x83) and not GEN_RULES['ovshare'])):
        kinds.append('overlay-missing')
    elif link and black[1] and ltype in (0x81, 0x83) and not GEN_RULES['tgen']:
        kinds.append('overlay-texgen')   # LSW2's constant env matrix instead of the PS2 camera half-vector matrix
    return kinds, P, Q


def audit(only=None, with_mesh=True, listing=False, log=print):
    files = sorted(glob.glob(os.path.join(SRC, '**', '*.gsc'), recursive=True))
    if only: files = [f for f in files if os.path.splitext(os.path.basename(f))[0].lower() in only]
    tot = {'before': collections.Counter(), 'after': collections.Counter()}
    mats_hit = {'before': 0, 'after': 0}; nall = 0; t0 = time.time()
    for f in files:
        gb = open(f, 'rb').read(); c = {t: (p, s) for t, p, s in chunks(gb)[0]}
        mp, ms = c['MS00']; n = struct.unpack_from('<I', gb, mp + 8)[0]; chunk = gb[mp:mp + ms]
        vr, black, ta, rgb = scene_stats(gb, c, n, with_mesh)
        stats = []
        for i in range(n):
            t = struct.unpack_from('<i', gb, mp + 16 + i * 464 + 0x1a4)[0]
            stats.append(dict(v=vr.get(i), t=(ta[t] if 0 <= t < len(ta) else None) if t >= 0 else None,
                              rgb=rgb[t] if 0 <= t < len(rgb) else 255))
        if GEN_RULES['split']:   # same rule as gen_disp.matfix_passes (pass B is an extra copy, not listed)
            for i in range(n):
                g = chunk[16 + i * 464:16 + (i + 1) * 464]; a_ = struct.unpack_from('<I', g, 0x16c)[0]
                t = struct.unpack_from('<i', g, 0x1a4)[0]; at = (a_ >> 20) & 7
                if (a_ & 15 and 0 <= t < len(ta) and ta[t] and g[0x170] & 3 in (1, 3) and at in (2, 3, 5, 6)
                        and g[0x1c5] not in (0x81, 0x83)
                        and ms00.alpha_class(stats[i], ms00.GS_ATST[at], (a_ >> 23) & 0xff)[0] == 'mixed'):
                    stats[i]['split'] = 'A'
        old = os.environ.get('MS_MATFIX'); os.environ['MS_MATFIX'] = '0'
        conv0 = ms00.convert(chunk)
        if old is None: del os.environ['MS_MATFIX']
        else: os.environ['MS_MATFIX'] = old
        conv1 = ms00.convert(chunk, stats=stats); notes = ms00.convert.notes
        name = os.path.basename(f)
        for i in range(n):
            nall += 1
            g = chunk[16 + i * 464:16 + (i + 1) * 464]
            st_before = dict(stats[i]); st_after = stats[i]
            lk = struct.unpack_from('<I', g, 0x168)[0]
            lt = chunk[16 + (lk - 1) * 464 + 0x1c5] if 0 < lk <= n else None
            k0, P, _ = judge(g, conv0[16 + i * 724:16 + (i + 1) * 724], st_before, black[i], True, lt)
            k1, _, Q = judge(g, conv1[16 + i * 724:16 + (i + 1) * 724], st_after, black[i], False, lt)
            for k in k0: tot['before'][k] += 1
            for k in k1: tot['after'][k] += 1
            mats_hit['before'] += bool(k0); mats_hit['after'] += bool(k1)
            if listing and (k0 or k1):
                log('%-24s mat %3d  ps2[%s %s %s/%s ref %#x %s z%s light%d sp %#x]  before: %-40s after: %-30s fix: %s'
                    % (name, i, 'tex' if P['tex'] else 'col', P['blend'], P['atst'], P['afail'], P['aref'],
                       'v=%s' % (stats[i]['v'],), int(P['zwrite']), P['light'], P['sp'], ','.join(k0) or '-',
                       ','.join(k1) or '-', ','.join(notes[i]) or '-'))
    log('\n%d scenes, %d materials (%.0f s)' % (len(files), nall, time.time() - t0))
    for when in ('before', 'after'):
        log('%-6s: %d materials differ;  ' % (when, mats_hit[when]) + ', '.join('%s %d' % (k, tot[when][k]) for k in KINDS if tot[when][k]))
    return tot, mats_hit


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--no-mesh', action='store_true', help='skip OBJ0 decoding (vertex alpha unknown)')
    ap.add_argument('--list', action='store_true', help='one line per differing material')
    ap.add_argument('--out', default='')
    a = ap.parse_args()
    out = open(a.out, 'w') if a.out else None
    def log(s):
        print(s)
        if out: out.write(s + '\n')
    audit({x.strip().lower() for x in a.only.split(',') if x.strip()} or None, not a.no_mesh, a.list, log)
