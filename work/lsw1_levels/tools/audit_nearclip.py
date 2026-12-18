"""Issue #115, everywhere: moving objects that come to rest within one PSP depth step of a parallel surface. No emulator.

The port draws LSW1's gameplay with near clip 0.1 (lsw1_install.psp_nearclip; LSW1: 0.021 on the PS2's 24-bit depth) on
the PSP's 16-bit depth buffer. One depth step at distance z is about z^2 / (near * 65536): 1.5 cm at 10 units. Static
coplanar layers are ordered by gen_disp (order_decals, depth_layers); where an animation leaves an object, nothing is,
so a face that comes to rest parallel to another surface and closer to it than one step z-fights with it in play
(Retake_D: the raised portcullis gate1 4.6 mm behind the wall above its archway showed through it as a lattice).
lsw1_install.PSP_NEARCLIP raises the near clip of such areas; this audit finds them and works out the value.

What it does, per gameplay area (lsw1_manifest.kind() == 'play': the 62 play areas and the Diner map_e):
  * Every animated instance (INST tail word 2 != 0) with an ALIB anim (IABL record +0x5c): obstacles' doors, gates, pads
    and lifts, Force objects, chain gadgets and ambient movers alike (obstacle obj= pieces are marked * in the output).
  * Its held poses: every key time of an anim node after which no channel changes until the next key, and the last key
    (a door's open pose, a pad's pressed pose, a gate's raised pose, each stop of a multi-step chain). Channels 0-2:
    world-space offsets from the instance position (alib.eject); 3-5: Euler angles (radians; their defaults are the
    instance's), applied as the change from the rest pose about the object's own axes; 6-8: absolute, signed scale (a
    mirrored instance has e.g. (1, -1, 1); the sign is taken out of the instance's rows once). Self-check: the rest
    pose must give back each instance's own axes; it guards only the mirror sign (the rotation is INST's), and failures
    are reported and left out. The anim's absolute rest angles are also compared with INST and counted (informational).
  * Its faces in each held pose against the scenery in its INST pose: instances that are not animated and whose special
    name the area's .txt / .for does not mention (those are other obstacle states, blow-up and Force pieces, shown and
    hidden by gameplay). A pair is two faces parallel within ~25 degrees (COS_PAR), either winding: the port draws
    LSW1's meshes two-sided (gen_disp / emit: LSW1's winding is inconsistent), so they z-fight either way. Points of one lie,
    seen along the other's normal, over the other and less than GAP_MAX from its plane (sampled at 36 points a
    triangle; faces that cross each other are skipped: they meet along a line on any depth buffer). Its gap is the
    smallest such distance that has MIN_AREA (25 cm^2, a few pixels at 10 units) within it.
  * A narrow visibility test: from each sample, just in front of both faces, a ray of RAY_LEN (2 cm) along the static
    face's normal. A sample does not count where that ray meets an opaque triangle (MS00 +0x16c blend nibble 0) of the
    scenery or of the moving object itself, either winding (two-sided: a back face hides too, and an object's back face
    against a wall is hidden by its own front face), i.e. opaque geometry directly in front of the pair within 2 cm.
    Blended layers and anything farther off or off that line are not considered. Retake_D gate1 keeps its pair with the wall's front face.
  * Not new, so left to the static passes: what the rest pose has already at the same distance (a face sliding along its
    plane).
  * Not a z-fight: objects that rest on top of scenery within XDECAL_GAP (gen_disp.depth_layers draws them 16 steps
    nearer wherever they move, so they win against a surface a few mm away without flicker: shadows, decals). "On top"
    is the sign of the gap along the static face's normal, so it depends on that face's winding, which is inconsistent
    in LSW1; gen_disp's real rank is not read. The values of kamino_a, factory_b, temple_b, rescue_e, dooku_c,
    grievous_a, retake_f, factory_e, kamino_f, cruiser_c, factory_a, factory_f and gungan_c change when the actual
    ranks are used instead: check those areas in the emulator. (Retake_D gate1 gets rank 1 from its rest pose on
    obj 866, yet showed as an unbiased lattice in the emulator: open question, see PORT_NOTES #115.)
  * A hit: the gap is under one step at CAM_MID at the area's PSP near clip without PSP_NEARCLIP (max(LSW1's gameplay
    value, 0.1)) and at least one PS2 step at CAM_FAR with LSW1's own near clip (closer than that LSW1 z-fights or relies
    on draw order too: 'coplanar', not a hit). It asks for the near clip that makes one step at CAM_MID no larger than
    the gap, 100 / (gap * 65536), rounded up to 0.1 and capped at NEAR_CAP 0.5: TT's PSP data never goes above 0.5 for
    on-foot areas whose PS2 near clip is ~0.021, the PSP GE drops whole triangles that cross the near plane, and
    specials are not guard-band clipped. Gaps the cap leaves open (under 3.1 mm at 10 units) are listed per area.
    Poses whose rotation needs the Euler order are 'rotation?' and not counted.

Camera distance: CAM_MID 10 units is inferred from one view in Retake_D (#115): the lattice (4.6 mm) showed with near
0.1, where that is one step at 5.5 units, and the wall was clean with the live near clip at 0.4, where it is one step at
11 units; so that camera looked at the archway from between 5.5 and 11 units. No other area was looked at. The value an
area asks for scales with the distance squared (12 units asks 1.44 times as much, 8 units 0.64 times). CAM_FAR 12 only
widens the search and sets the PS2 threshold. Surfaces seen from farther than CAM_MID can still z-fight.

What it does not cover:
  * poses between keys (a door passing a wall while it moves); the Euler order is not known (single-axis rotations with
    the other angles 0 are exact, the rest is listed as 'rotation?' and not counted);
  * two moving objects against each other, and moving objects against named specials the .txt / .for mentions;
  * characters, pickups, particles, blow-up debris and scripted moves (positions set by code, .ai2 / .scp), and
    terrain-only platforms (.ter);
  * rest-pose (INST) pairs: the static scene, ordered by gen_disp's decal / layer passes (LSW1-PSP/tools/zfight.py);
  * whether a pair can be seen at all beyond the short ray: hidden behind other geometry farther off, inside a closed
    object, the object never triggered or hidden when it gets there. The hits are candidates from the data; nothing
    beyond Retake_D was checked in the emulator.
  * areas in EXEMPT_AREA: Negotiations_A (no gameplay nearclip line for psp_nearclip to raise) and the Diner (map_e).
PASS when Retake_D gate1 is reported (positive control) and every hit area has a PSP_NEARCLIP value at least its
requirement (or an EXEMPT / EXEMPT_AREA entry); FAIL otherwise.
  tools/venv/Scripts/python.exe work/lsw1_levels/tools/audit_nearclip.py [LSW1 levels dir] [area ...] [-v]
  (-v also lists every hit, the pairs that are only coplanar and the 'rotation?' ones)
"""
import ast, glob, math, os, re, struct, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools')); sys.path.insert(0, HERE)
import geom, emit, alib
from nu20 import chunks
from lsw1_manifest import kind

CAM_MID, CAM_FAR = 10.0, 12.0
PSP_NEAR = 0.1                         # psp_nearclip's floor
GAP_MAX = CAM_FAR ** 2 / (PSP_NEAR * 65536)
MIN_AREA = 25e-4                       # 25 cm^2 (5 x 5 cm): a few pixels at CAM_MID (480 pixels across a ~11.5-unit-wide view)
COS_PAR = 0.9                          # faces parallel within ~25 degrees (either winding)
GAP_BIN = 2.5e-4                       # pairs are told apart by gap in 0.25 mm steps
XDECAL_GAP = 0.004                     # gen_disp.XDECAL_GAP
RAY_LEN = 0.02                         # visibility rays: 2 cm in front of the static face
NEAR_CAP = 0.5                         # PSP_NEARCLIP's ceiling (TT: at most 0.5 for on-foot areas with a PS2 near clip ~0.021)
FLT_MAX = 3.0e38
SELF_BAD = []; SELF_OK = [0, 0]; ANG = [0, 0]           # pose_matrix(M, rest, rest) == M check
# (area, instance name) -> why a hit needs no near clip raise
EXEMPT = {}
# area -> why its hits are not fixed by PSP_NEARCLIP
EXEMPT_AREA = {
    'negotiations_a': 'its .txt has no settings block, so the engine default near clip applies and psp_nearclip has no '
                      'nearclip line to raise; giving it one is a separate change (open)',
    'map_e': 'the Diner (hub): tight cameras, no flicker reported; it keeps 0.1 (diner_install calls psp_nearclip '
             'without an area)',
}


def psp_nearclip_table():
    """lsw1_install.PSP_NEARCLIP, read from its source (the installer imports the whole toolchain)."""
    src = open(os.path.join(HERE, 'lsw1_install.py'), encoding='latin-1').read()
    m = re.search(r'(?ms)^PSP_NEARCLIP\s*=\s*(\{.*?\})\s*$', src)
    return ast.literal_eval(m.group(1)) if m else {}


def gameplay_near(txt):
    """Smallest nearclip of the .txt's gameplay settings blocks (cut_scene_only blocks skipped), None if it sets none."""
    v = []
    for b in re.findall(r'(?is)settings_start.*?settings_end', txt):
        if re.search(r'(?im)^\s*cut_scene_only\s*$', b): continue
        v += [float(x) for x in re.findall(r'(?im)^\s*nearclip\s*=\s*(-?[\d.]+)', b)]
    return min(v) if v else None


def anim_nodes(blk):
    """ALIB anim block -> [(defaults[9], {channel: [(time, value)]})] per node (first element of each node)."""
    U = lambda o: struct.unpack_from('<I', blk, o)[0]
    R = lambda o: o + struct.unpack_from('<i', blk, o)[0] if U(o) else None
    out = []; arr = R(0xc)
    for i in range(U(8)):
        N = R(arr + 4 * i)
        if not U(N): continue
        X = R(R(N + 8))
        if X is None or blk[X + 0xc] != 9: continue
        d = struct.unpack_from('<9f', blk, R(X + 4)); C = R(X + 8); ch = {}
        for q in range(9):
            Y = R(C + 4 * q) if C is not None else None
            if Y is None: continue
            ko = R(Y + 4)
            ks = [struct.unpack_from('<4f', blk, ko + 16 * z) for z in range(U(Y + 8))]
            if ks: ch[q] = [(k[0], k[3]) for k in ks]
        out.append((d, ch))
    return out


def _val(keys, t):
    if t <= keys[0][0]: return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= t <= t1: return v0 if t1 <= t0 else v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return keys[-1][1]


def held_poses(nodes):
    """-> [(node, time, values[9])]: the rest pose (first key of node 0) first, then every held pose."""
    out = []
    for ni, (d, ch) in enumerate(nodes):
        if not ch: continue
        ts = sorted({k[0] for ks in ch.values() for k in ks})
        val = lambda t: [(_val(ch[q], t) if q in ch else None) for q in range(9)]
        for i, t in enumerate(ts):
            v = val(t)
            if i + 1 < len(ts):
                v2 = val(ts[i + 1])
                if any(a is not None and abs(a - b) > 1e-5 for a, b in zip(v, v2)): continue
            out.append((ni, t, v))
        if ni == 0: out.insert(0, (0, ts[0], val(ts[0])))
    return out


def _rot(e):
    cx, sx, cy, sy, cz, sz = math.cos(e[0]), math.sin(e[0]), math.cos(e[1]), math.sin(e[1]), math.cos(e[2]), math.sin(e[2])
    rx = np.array([[1, 0, 0], [0, cx, sx], [0, -sx, cx]]); ry = np.array([[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]])
    rz = np.array([[cz, sz, 0], [-sz, cz, 0], [0, 0, 1]])
    return rx @ ry @ rz                  # row vectors: x first, then y, then z


def pose_matrix(m, d, rest, v):
    """Instance matrix m (4x4, row vectors) moved from the anim's rest values to values v (None: channel not keyed)
    -> (matrix, exact): exact unless the rotation changes about more than one axis or about one axis while another
    Euler angle is not 0 (then the unknown Euler order matters)."""
    lin = m[:3, :3]; sc = np.linalg.norm(lin, axis=1)
    if (sc < 1e-6).any(): return None, False     # collapsed (shown by scale) instances: not modelled
    g = lambda vals, q, dflt: vals[q] if vals[q] is not None else (d[q] if d[q] < FLT_MAX else dflt)
    # the anim's scale is signed (a mirrored instance has e.g. (1, -1, 1)): take the sign out of the rows with the rest
    # scale, or the mirror is applied twice
    rs = np.array([g(rest, 6 + i, sc[i]) for i in range(3)])
    U = lin / (sc * np.where(rs < 0, -1.0, 1.0))[:, None]
    s1 = np.array([g(v, 6 + i, sc[i]) for i in range(3)])
    de = [g(v, 3 + i, 0.0) - g(rest, 3 + i, 0.0) for i in range(3)]
    off = np.array([g(v, i, 0.0) for i in range(3)])
    out = np.eye(4)
    out[:3, :3] = np.diag(s1) @ _rot(de) @ U
    out[3, :3] = m[3, :3] + off
    ch = [i for i in range(3) if abs(de[i]) > 1e-4]
    z = lambda x: abs(math.remainder(x, 2 * math.pi)) < 1e-3
    exact = not ch or (len(ch) == 1 and all(z(g(v, 3 + i, 0.0)) and z(g(rest, 3 + i, 0.0)) for i in range(3) if i != ch[0]))
    return out, exact


def _inside(P, T, n):
    """P (k, m, 3) points, T (k, 3, 3) triangles, n (k, 3) -> (k, m) strictly inside (projected on n)."""
    a, b, c = T[:, None, 0], T[:, None, 1], T[:, None, 2]
    s = lambda u, w: (np.cross(u, w) * n[:, None, :]).sum(-1)
    s0, s1, s2 = s(b - a, P - a), s(c - b, P - b), s(a - c, P - c)
    e = 1e-9
    return ((s0 > e) & (s1 > e) & (s2 > e)) | ((s0 < -e) & (s1 < -e) & (s2 < -e))


def _samples(T, n=6):
    """n*n points per triangle (the centroids of its n*n sub-triangles), each standing for 1/(n*n) of its area."""
    w = [((i + 1 / 3) / n, (j + 1 / 3) / n) for i in range(n) for j in range(n - i)]
    w += [((i + 2 / 3) / n, (j + 2 / 3) / n) for i in range(n - 1) for j in range(n - 1 - i)]
    w = np.array([(1 - a - b, a, b) for a, b in w])
    return np.einsum('sk,tkd->tsd', w, T)


def pairs(TA, OA, TB, IB, OB, gap_max):
    """Triangles TA of the moving instance against TB (instances IB). For each pair of faces parallel within COS_PAR (either winding):
    the part of either one that lies, seen along the other's normal, over the other and less than gap_max from its plane
    (pairs that cross each other are skipped: they meet along a line on every depth buffer).
    -> {(instance, smallest distance in GAP_BIN steps): [area within gap_max, signed smallest distance, same-facing]}."""
    out = {}
    if not len(TA) or not len(TB): return out
    nA = np.cross(TA[:, 1] - TA[:, 0], TA[:, 2] - TA[:, 0]); aA = np.linalg.norm(nA, axis=1)
    nB = np.cross(TB[:, 1] - TB[:, 0], TB[:, 2] - TB[:, 0]); aB = np.linalg.norm(nB, axis=1)
    ka, kb = aA > 1e-10, aB > 1e-10
    TA, nA, aA, OA = TA[ka], nA[ka] / aA[ka, None], aA[ka] / 2, OA[ka]
    TAo = TA[OA]                              # the moving object's own opaque faces hide its other side too
    TB, nB, aB, IB, OB = TB[kb], nB[kb] / aB[kb, None], aB[kb] / 2, IB[kb], OB[kb]
    lo, hi = TB.min(1), TB.max(1)
    SA = _samples(TA); SB = _samples(TB); eps = 1e-5
    for i in range(len(TA)):
        amn, amx = TA[i].min(0) - gap_max, TA[i].max(0) + gap_max
        j = np.nonzero(((lo <= amx) & (hi >= amn)).all(1))[0]
        if not len(j): continue
        j = j[np.abs(nB[j] @ nA[i]) > COS_PAR]                 # drawn two-sided: either winding z-fights
        if not len(j): continue
        k = len(j)
        dA = np.einsum('sd,kd->ks', SA[i], nB[j]) - (TB[j, 0] * nB[j]).sum(1)[:, None]        # A's samples to B's plane
        inA = _inside(np.repeat(SA[i][None], k, 0), TB[j], nB[j])
        dB = ((SB[j] - TA[i, 0]) @ nA[i]) * np.sign(nB[j] @ nA[i])[:, None]               # B's samples to A's plane, along nB
        inB = _inside(SB[j], np.repeat(TA[i][None], k, 0), np.repeat(nA[i][None], k, 0))
        cross = ((inA & (dA > eps)).any(1) & (inA & (dA < -eps)).any(1)) | ((inB & (dB > eps)).any(1) & (inB & (dB < -eps)).any(1))
        bA = inA & (np.abs(dA) < gap_max); bB = inB & (np.abs(dB) < gap_max)
        for q in np.nonzero((bA.any(1) | bB.any(1)) & ~cross)[0]:
            # visibility, roughly: from each sample, just in front of both faces, a ray of RAY_LEN along the static face's
            # normal (the side the camera must be on to see it); where it meets an opaque triangle of the scenery or of the
            # object itself (either winding: drawn two-sided; not blended layers), that triangle is drawn over the pair
            n = nB[j[q]]
            cm = OB
            pa = SA[i][bA[q]]; da = dA[q][bA[q]]; pb = SB[j[q]][bB[q]]; db = -dB[q][bB[q]]
            st = np.concatenate([pa - np.outer(da, n) + np.outer(np.maximum(da, 0) + 1e-3, n),
                                 pb + np.outer(np.maximum(db, 0) / abs(n @ nA[i]) + 1e-3, n)])
            TO = np.concatenate([TB[cm], TAo]); vis = ~covered(st, n, TO, TO.min(1), TO.max(1))
            va, vb = vis[:len(pa)], vis[len(pa):]
            ov = max(va.sum() / len(SA[i]) * aA[i], vb.sum() / len(SB[j[q]]) * aB[j[q]])
            if ov <= 0: continue
            sg = np.concatenate([da[va], db[vb]])                       # + : the moving face in front of the other
            g = float(sg[np.argmin(np.abs(sg))])
            r = out.setdefault((int(IB[j[q]]), int(round(abs(g) / GAP_BIN))), [0.0, g, bool(n @ nA[i] > 0)])
            r[0] += float(ov)
    return out


def covered(P, n, T, lo, hi, L=None):
    """Rays from points P (m, 3) along unit n, length L (RAY_LEN): does each one hit a triangle of T (Moller-Trumbore)?"""
    L = RAY_LEN if L is None else L
    out = np.zeros(len(P), bool)
    if not len(P): return out
    E = P + n * L
    smn, smx = np.minimum(P, E).min(0), np.maximum(P, E).max(0)
    k = np.nonzero(((lo <= smx) & (hi >= smn)).all(1))[0]
    if not len(k): return out
    v0, e1, e2 = T[k, 0], T[k, 1] - T[k, 0], T[k, 2] - T[k, 0]
    h = np.cross(n, e2); a_ = (e1 * h).sum(1)
    ok = np.abs(a_) > 1e-12
    v0, e1, e2, h, a_ = v0[ok], e1[ok], e2[ok], h[ok], a_[ok]
    if not len(a_): return out
    f = 1.0 / a_
    sv = P[:, None, :] - v0[None]                                        # (m, k, 3)
    u = f * (sv * h).sum(2)
    qv = np.cross(sv, e1[None])
    v = f * (qv @ n)
    t = f * (qv * e2[None]).sum(2)
    return ((u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t <= L)).any(1)


def force_names(gp):
    """Lower-case names of the area's Force objects (the .for next to the .gsc)."""
    import forcefile
    fp = os.path.splitext(gp)[0] + '.for'
    d = open(fp, 'rb').read() if os.path.exists(fp) else b''
    return {e['name'].lower() for e in forcefile.read_lsw1(d)} if len(d) > 8 and d[0] > 6 else set()


def scene(gp, txt):
    gb = open(gp, 'rb').read(); c = {t: (o, s) for t, o, s in chunks(gb)[0]}
    if not all(k in c for k in ('OBJ0', 'INST', 'IABL', 'ALIB', 'SPEC', 'NTBL')): return []
    objs = geom.ps2_objects(gb[c['OBJ0'][0]:c['OBJ0'][0] + c['OBJ0'][1]], c['OBJ0'][0])
    ip = c['INST'][0]; ni = struct.unpack_from('<I', gb, ip + 8)[0]
    names = {}; sp = c['SPEC'][0]; np_ = c['NTBL'][0]
    for i in range(struct.unpack_from('<I', gb, sp + 8)[0]):
        inst, no = struct.unpack_from('<II', gb, sp + 16 + i * 80 + 64)
        names.setdefault(inst, gb[np_ + 0xc + no:gb.index(b'\0', np_ + 0xc + no)].decode('latin-1'))
    obst = {m.lower() for b in re.findall(r'(?is)obstacle_start(.*?)obstacle_end', txt)
            for m in re.findall(r'(?im)^[ \t]*obj="([^"]+)"', b)}
    otris = {}
    mp = c['MS00'][0]; nmat = struct.unpack_from('<I', gb, mp + 8)[0]
    opaque_mat = lambda m: m < nmat and gb[mp + 16 + m * 464 + 0x16c] & 0xf == 0     # blend nibble 0: no alpha / additive
    oopq = {}
    def tris(k):
        if k not in otris:
            t = []; o = []
            for p in objs[k]['parts'] if k < len(objs) else []:
                op = opaque_mat(p['material'])
                for s in emit.ps2_strips(p):
                    for j in range(len(s) - 2):
                        a, b, cc = s[j][:3], s[j + 1][:3], s[j + 2][:3]
                        t.append((a, b, cc) if j % 2 == 0 else (a, cc, b)); o.append(op)
            otris[k] = np.array(t, float).reshape(-1, 3, 3); oopq[k] = np.array(o, bool)
        return otris[k]
    M = [np.array(struct.unpack_from('<16f', gb, ip + 16 + i * 80)).reshape(4, 4) for i in range(ni)]
    K = [struct.unpack_from('<I', gb, ip + 16 + i * 80 + 64)[0] & 0xffff for i in range(ni)]
    xf = lambda T, m: T @ m[:3, :3] + m[3, :3]
    W, WI, WO = [], [], []
    for i in range(ni):
        t = tris(K[i])
        if len(t): W.append(xf(t, M[i])); WI.append(np.full(len(t), i)); WO.append(oopq[K[i]])
    if not W: return []
    W = np.concatenate(W); WI = np.concatenate(WI); WO = np.concatenate(WO)
    wlo, whi = W.min(1), W.max(1)
    animated = [i for i in range(ni) if struct.unpack_from('<I', gb, ip + 16 + i * 80 + 72)[0]]
    # the other side of a pair: scenery that is always drawn. Animated instances and named specials the area's .txt or
    # .for refers to (the other states of obstacles, blow-up and Force pieces: X / Xb / X_exp / X_pop) are shown and
    # hidden by gameplay, so they are left out.
    toggled = {m.lower() for m in re.findall(r'"([^"]+)"', txt)} | force_names(gp)
    static = np.ones(ni, bool); static[animated] = False
    for i, nm in names.items():
        if nm.lower() in toggled: static[i] = False
    static = static[WI]
    ia = c['IABL'][0]; nrec = struct.unpack_from('<I', gb, ia + 8)[0]
    a = gb[c['ALIB'][0]:c['ALIB'][0] + c['ALIB'][1]]; bl = alib.blocks(a)
    found = []
    for r, inst in enumerate(animated[:nrec]):
        k = struct.unpack_from('<I', gb, ia + 16 + 96 * r + 0x5c)[0] & 0xffff
        if k not in bl or not len(tris(K[inst])): continue
        nodes = anim_nodes(a[bl[k][0]:bl[k][1]])
        if not nodes: continue
        hp = held_poses(nodes)
        if not hp: continue
        rest = hp[0][2]
        # self-check 1, mirror sign: pose_matrix at rest must give back the instance's own axes. It takes the rotation from
        # INST and only the sign from the anim's scale, so this guards the sign (a mirrored instance flipped twice) and
        # nothing else. The length of an axis may differ: the anim's scale is absolute, and some objects rest collapsed
        # (scale 0) until the anim shows them.
        m0, _ = pose_matrix(M[inst], nodes[0][0], rest, rest)
        if m0 is None: continue
        r0, r1 = m0[:3, :3], M[inst][:3, :3]
        l0, l1 = np.linalg.norm(r0, axis=1), np.linalg.norm(r1, axis=1)
        ax = l0 > 1e-6
        if ax.any() and np.abs(r0[ax] / l0[ax, None] - r1[ax] / l1[ax, None]).max() > 1e-3:
            SELF_BAD.append('%s %s: rest pose %s, INST %s' % (os.path.basename(gp), names.get(inst, 'inst %d' % inst),
                                                            np.round(m0[:3, :3], 3).tolist(), np.round(M[inst][:3, :3], 3).tolist()))
            continue                                                         # its poses would be wrong
        SELF_OK[0] += 1
        if np.abs(l0 - l1).max() > 1e-3 * max(1.0, l1.max()): SELF_OK[1] += 1
        # self-check 2, informational: the anim's absolute rest angles (channels 3-5, x then y then z) and signed scale
        # against INST's axes. Not used for the poses (they apply angle changes to INST), so a mismatch here only says
        # the Euler order or a shared anim (one anim, several instances turned differently) makes the angles unusable.
        d0 = nodes[0][0]; gv = lambda q, df: rest[q] if rest[q] is not None else (d0[q] if d0[q] < FLT_MAX else df)
        sg = np.array([gv(6 + q, 1.0) for q in range(3)])
        ra = np.diag(np.where(sg < 0, -1.0, 1.0)) @ _rot([gv(3 + q, 0.0) for q in range(3)])
        if ax.all(): ANG[0 if np.abs(ra - r1 / l1[:, None]).max() < 1e-3 else 1] += 1
        T0 = tris(K[inst]); seen = set(); before = None
        for ni_, t, v in hp[1:]:
            mm, exact = pose_matrix(M[inst], nodes[ni_][0], rest, v)
            if mm is None: continue
            TA = xf(T0, mm)
            if np.abs(TA - xf(T0, M[inst])).max() < 1e-3: continue          # no move
            key = tuple(np.round(mm.ravel(), 4))
            if key in seen: continue
            seen.add(key)
            lo, hi = TA.reshape(-1, 3).min(0) - GAP_MAX - RAY_LEN, TA.reshape(-1, 3).max(0) + GAP_MAX + RAY_LEN
            sel = ((wlo <= hi) & (whi >= lo)).all(1) & static
            hits = pairs(TA, oopq[K[inst]], W[sel], WI[sel], WO[sel], GAP_MAX)
            if not hits: continue
            if before is None:
                TR = xf(T0, M[inst]); lo2, hi2 = TR.reshape(-1, 3).min(0) - GAP_MAX - RAY_LEN, TR.reshape(-1, 3).max(0) + GAP_MAX + RAY_LEN
                s2 = ((wlo <= hi2) & (whi >= lo2)).all(1) & static
                before = pairs(TR, oopq[K[inst]], W[s2], WI[s2], WO[s2], GAP_MAX)
                # resting within XDECAL_GAP of scenery, gen_disp.depth_layers gives it a layer: drawn DECAL_ZBIAS (16) steps
                # nearer wherever the animation takes it, so it wins against a surface a few mm away, without flicker.
                # The sign (on top) is taken along the static face's normal, so it depends on that face's winding
                layered = sum(x[0] for x in before.values() if 1e-5 < x[1] < XDECAL_GAP) >= MIN_AREA   # on top: it gets the rank
            # what the rest pose already has at the same distance (from any static surface) is not new: a decal or shadow
            # that slides along its floor keeps its layer (depth_layers' rank is drawn with it)
            P, R = {}, {}
            for (j, gbin), x in hits.items(): P[gbin] = P.get(gbin, 0.0) + x[0]
            for (j, gbin), x in before.items(): R[gbin] = R.get(gbin, 0.0) + x[0]
            near3 = lambda D, b: sum(D.get(b + q, 0.0) for q in (-1, 0, 1))
            if layered: continue
            per = {}
            for (j, gbin), (ov, g, same) in hits.items():
                ov *= max(0.0, 1.0 - near3(R, gbin) / near3(P, gbin))
                if ov > 0: per.setdefault(j, []).append((g, ov, same))
            for j, bins in per.items():
                if sum(b[1] for b in bins) < MIN_AREA: continue
                found.append(dict(inst=inst, name=names.get(inst, 'inst %d' % inst), obstacle=names.get(inst, '').lower() in obst,
                                  node=ni_, t=t, other=j, oname=names.get(j, 'obj %d' % K[j]), bins=sorted(bins, key=lambda b: abs(b[0])),
                                  move=tuple(float(x) for x in mm[3, :3] - M[inst][3, :3]), exact=exact))
    return found


def main():
    args = [x for x in sys.argv[1:] if not x.startswith('-')]; verbose = '-v' in sys.argv
    dirs = [x for x in args if os.path.isdir(x)]; only = {x.lower() for x in args if not os.path.isdir(x)}
    src = dirs[0] if dirs else os.path.join(ROOT, 'LSW1-PSP', 'work', 'lsw1', 'levels')
    table = psp_nearclip_table()
    areas = []
    for gp in sorted(glob.glob(os.path.join(src, '**', '*.gsc'), recursive=True)):
        an = os.path.splitext(os.path.basename(gp))[0].lower()
        if os.path.basename(os.path.dirname(gp)).lower() != an: continue          # work copies (tmp, jim)
        if kind(an) != 'play' or an == 'titles' or (only and an not in only): continue
        tp = os.path.splitext(gp)[0] + '.txt'
        if os.path.exists(tp): areas.append((an, gp, open(tp, 'rb').read().decode('latin-1')))
    if not areas: sys.exit('no LSW1 gameplay areas under %s' % src)
    need = {}; opened = {}; noline = set(); control = False; ncop = 0; nrot = 0; nhit = 0
    print('areas %d, camera %g / %g units, gap limit %.1f mm' % (len(areas), CAM_MID, CAM_FAR, GAP_MAX * 1000))
    for an, gp, txt in areas:
        own = gameplay_near(txt)
        base = max(own if own is not None else PSP_NEAR, PSP_NEAR)
        ps2 = CAM_FAR ** 2 / ((own if own is not None else 0.021) * 2 ** 24)
        step = CAM_MID ** 2 / (base * 65536)
        for h in scene(gp, txt):
            cop = sum(o for g, o, _ in h['bins'] if abs(g) < ps2)
            acc = 0.0; g = None
            for gg, o, same in h['bins']:                    # smallest gap (past LSW1's own step) with MIN_AREA within it
                if abs(gg) < ps2: continue
                acc += o
                if acc >= MIN_AREA: g = gg; break
            if g is None or abs(g) >= step:
                if cop >= MIN_AREA:
                    ncop += 1
                    if verbose: print('  %-14s %-22s t=%-5g -> %-22s coplanar %.1f cm2' % (an, h['name'], h['t'], h['oname'], cop * 1e4))
                continue
            req = CAM_FAR ** 2 / (abs(g) * 65536); req10 = CAM_MID ** 2 / (abs(g) * 65536)
            area = sum(o for gg, o, _ in h['bins'] if ps2 <= abs(gg) < step)
            cls = 'HIT' if h['exact'] else 'rotation?'
            line = '%-14s %-22s n%d t=%-5g -> %-22s gap %6.2f mm  area %6.1f cm2 (coplanar %5.1f)  move (%.2f %.2f %.2f)  near %.2f @%g, %.2f @%g  %s' % (
                an, h['name'] + ('*' if h['obstacle'] else ''), h['node'], h['t'], h['oname'], g * 1000, area * 1e4, cop * 1e4,
                *h['move'], req10, CAM_MID, req, CAM_FAR, cls)
            if cls != 'HIT':
                nrot += 1
                if verbose: print('  ' + line)
                continue
            nhit += 1
            if verbose: print('  ' + line)
            if an == 'retake_d' and h['name'].lower() == 'gate1' and abs(g) < 0.005: control = True   # 4.6 mm, the wall's front
            if (an, h['name'].lower()) in EXEMPT:
                if verbose: print('    exempt: ' + EXEMPT[(an, h['name'].lower())])
                continue
            full = math.ceil(req10 * 10 - 1e-9) / 10; v = min(NEAR_CAP, full)
            if v > need.get(an, (0.0,))[0]: need[an] = (v, line.split(None, 1)[1])
            if full > NEAR_CAP: opened.setdefault(an, []).append((abs(g), h['name'], h['oname'], area))
            if own is None: noline.add(an)
    print('hits %d%s; pairs only coplanar (LSW1 too) %d, rotation order unknown %d' % (
        nhit, '' if verbose else ' (-v lists them all, and the others)', ncop, nrot))
    print('self-check: %d animated instances give back their INST axes at rest (%d of them with another length: the '
          'anim\'s own scale, e.g. collapsed until shown), %d do not (left out)' % (SELF_OK[0], SELF_OK[1], len(SELF_BAD)))
    for x in SELF_BAD: print('  ' + x)
    print('  (informational) the anim\'s absolute rest angles rebuild INST\'s axes for %d, not for %d (Euler order, shared '
          'anims); the poses use angle changes on INST instead' % tuple(ANG))
    bad = []
    if not control and (not only or 'retake_d' in only): bad.append('positive control missing: retake_d gate1 not reported (the audit is wrong)')
    for an, (v, why) in sorted(need.items()):
        have = table.get(an, PSP_NEAR)
        print('%-14s needs near clip %.1f, PSP_NEARCLIP %s  (narrowest: %s)' % (an, v, table.get(an, '-'), why))
        if an in EXEMPT_AREA: print('    exempt: ' + EXEMPT_AREA[an])
        elif an in noline: bad.append('%s: no gameplay nearclip line for psp_nearclip to raise' % an)
        elif have + 1e-9 < v: bad.append('%s: PSP_NEARCLIP %g < %.1f' % (an, have, v))
    print('open at the %g cap (gaps under %.1f mm at %g units still z-fight):' % (NEAR_CAP, CAM_MID ** 2 / (NEAR_CAP * 65536) * 1000, CAM_MID))
    for an, L in sorted(opened.items()):
        L.sort(); objs = []
        for g_, a_, o_, ar in L:
            if a_ not in objs: objs.append(a_)
        print('  %-14s %3d pairs, %.2f-%.2f mm: %s' % (an, len(L), L[0][0] * 1000, L[-1][0] * 1000, ', '.join(objs[:12]) + (' ...' if len(objs) > 12 else '')))
    for b in bad: print('  ' + b)
    print('PASS' if not bad else 'FAIL')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
