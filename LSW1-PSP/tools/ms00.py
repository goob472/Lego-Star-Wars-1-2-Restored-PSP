"""MS00 (materials): PS2 464-byte records -> PSP 724-byte records.
PS2 bytes 0x158..0x1d0 map to PSP 0x25c..0x2d4 (the rest is runtime scratch, zero in files).
Fixes: field 0x168 (PSP 0x26c) is an index: 0 -> -1, n -> n-1; neutral PS2 colour 0.5,0.5,0.5 -> 1,1,1.

Render state (MATFIX, 2026-12-08). The PS2 attribute word (PS2 0x16c = PSP 0x270) and the alpha-fail word (PS2 0x170
= PSP 0x274) are copied unchanged, but the two engines turn them into different GPU state:

  LSW1 PS2 (SLUS_210.83, nu2api/nu3d/ps2/numtl.c): FUN_00141dc8 builds the GS packet, FUN_00143870 picks the VU program
    PRMODE  IIP = 0x170 bit 4, TME = tex != none, ABE = blend nibble != 0, FST = 0x170 bit 2
    ALPHA   by 0x16c & 0xf: 0,1,10..15 -> 0x44 (Cs-Cd)*As+Cd   2 -> 0x48 Cs*As+Cd   3 -> 0x42 Cd-Cs*As
            4 -> 0x49 Cd*As+Cd   5 -> 0x46 Cd-Cd*As   6 -> 0x89 Cd*As   7 -> 0x88 Cs*As   8 -> 0x0a Cs   9 -> 0x54 dst-alpha
    TEST    ATE = ABE, ATST = 0x16c bits 20-22 (GS: 0 NEVER 1 ALWAYS 2 LESS 3 LEQUAL 4 EQUAL 5 GEQUAL 6 GREATER 7 NOTEQUAL),
            AREF = bits 23-30 (alpha 0x80 = 1.0), AFAIL = 0x170 bits 0-1 (0 KEEP 1 FB_ONLY 2 ZB_ONLY 3 RGB_ONLY),
            ZTE = 1, ZTST = GEQUAL for depth mode (bits 14-15) 0/1, ALWAYS for 2/3;  ZBUF.ZMSK = depth mode 1/3
    light   bits 16-17: 0/3 lit, 1 = VU program 0x3161c0 (the env/gloss program, also used by 0x1c5 0x83), 2 = prelit;
            prelit materials whose 0x1c5 is 0x83 or has bit 0x10 (0x90/0x91/0x93) get light set +0x10 (FUN_0011cd30)
  LSW2 PSP (BOOT.BIN FUN_00037430, the per-material GE list built into PSP 0x000..0x25c):
    blend   0x270 & 0xf: 1 -> 0xdf000032 SRCALPHA/INVSRCALPHA   2 -> 0xdf0000a2 + FIXB ffffff (Cs*As+Cd)
            3 -> 0xdf00021a revsub (Cd*(1-Cs))   6 -> 0xdf00006a (Cd*2As)   0,4,5,7..15 -> ABE off (opaque)
            0x2c9 == 0x83 and untextured -> FIX/FIX blend by material alpha
    test    ATE only when blend != 0 and 0x2c9 not 0x81/0x83. Func from bits 20-22 (jump table 0x21d310):
            0 -> GREATER 4 + ZMSK  1 -> GREATER 4  2 LESS  3 LEQUAL  4 LEQUAL  5 GEQUAL  6 GREATER  7 NOTEQUAL,
            ref = bits 23-30 * 2 - 1. Untextured (or a non-alpha texture format) forces func 1. NO AFAIL on PSP.
    depth   bits 14-15: 0 GEQUAL+write 1 GEQUAL no write 2 ALWAYS+write 3 ALWAYS no write (PSP depth is reversed)
    light   bits 16-17: 0/3 LTE on (ambient = diffuse = colour, vertex colour ignored), 1 + white specular,
            2 LTE off (vertex colour; a mesh without colour uses 0x55 = colour, or black when bit 18 is set)
            0x2c9 0x81 forces 2; 0x81/0x83 map the texture from the normals (TMAP 0xc0000201)
    uv      0x2b3 (PS2 0x1af) != 0 -> texture-matrix UVs (TMAP 0xc0000101): the mesh's TEXSCALE/TEXOFFSET is ignored
    wrap    bits 8-9 / 10-11 value 1 or 3 -> clamp (PS2: only 1 clamps; LSW1 never uses 3), filter bits 4-5 as PS2.

Mismatches fixed here (MS_MATFIX=0 restores the old byte copy):
  * AFAIL FB_ONLY/RGB_ONLY (LSW1's default: GEQUAL 0x7d + RGB_ONLY on 2,600+ blended materials): the PS2 draws every
    pixel and only the passing ones write Z; the PSP discards the failing ones (translucent glass, floors, fades and
    soft texture edges vanished). Mapped to ALWAYS; Z write kept when (nearly) all pixels pass on PS2, dropped when
    none (or a minority) pass. `stats` (per material: vertex alpha range + texel alpha histogram) makes that exact;
    without stats the material keeps its Z write (LSW2's own default state).
  * NEVER + KEEP (LSW1's collision/helper blocks): PS2 draws nothing. Textured: LESS 0; untextured needs gen_disp
    to drop the parts (the PSP forces func 1 there).
  * Blend nibbles the PSP draws opaque: 10..15 -> 1 (PS2 standard alpha), 5 -> 1 (Cd*(1-As): exact for LSW1's black
    shadow textures), 4 -> 2 (Cd*(1+As) brighten: additive is the nearest PSP blend; approximate).
  * Light mode 1 with 0x2c9 0x81 -> 2 (what TT's PSP data does; the engine forces it anyway).
  * stats[i]['split'] 'A'/'B' (gen_disp.matfix_passes): a material drawn twice, A = PS2 test + depth write,
    B = complementary test without depth write - the exact PS2 AFAIL result in two PSP passes.
Proven equal, nothing to convert (VU microcode of SLUS_210.83, see the MATFIX notes in PORT_NOTES/report):
  * cull bits 12-13: only the prelit programs 0x338e50/0x336bb0 test facing (OPMULA/OPMSUB + FMAND, start parity
    vi05 = 1/0); FUN_00143870 picks them only when DAT_00340054 == 0, which is 1 in the ELF and never written, so
    the prelit no-cull program 0x312d40 runs; the lit programs have no facing test. LSW1 never culls scene geometry.
  * prelit light set +0x10 (0x1c5 bit 0x10): 0x312d40 never loads the light registers (VU 12-17, 20) and drops the
    material colour (VU 0x13), so the PS2 output is vertex colour x texture, like the PSP's unlit prelit draw.
"""
import struct, os
PS2, PSP = 464, 724

# ---------------------------------------------------------------- state decoders (shared with the audit tool)
PS2_BLEND = {0: 'Cs*As+Cd*(1-As)', 1: 'Cs*As+Cd*(1-As)', 2: 'Cs*As+Cd', 3: 'Cd-Cs*As', 4: 'Cd*As+Cd', 5: 'Cd*(1-As)',
             6: 'Cd*As', 7: 'Cs*As', 8: 'Cs', 9: 'Cs*Ad+Cd*(1-Ad)'}
PSP_BLEND = {1: 'Cs*As+Cd*(1-As)', 2: 'Cs*As+Cd', 3: 'Cd*(1-Cs)', 6: 'Cd*2As'}
GS_ATST = ('NEVER', 'ALWAYS', 'LESS', 'LEQUAL', 'EQUAL', 'GEQUAL', 'GREATER', 'NOTEQUAL')
PSP_ATST_MAP = {0: ('GREATER', 4, True), 1: ('GREATER', 4, False), 2: ('LESS',), 3: ('LEQUAL',), 4: ('LEQUAL',),
                5: ('GEQUAL',), 6: ('GREATER',), 7: ('NOTEQUAL',)}   # (func, fixed ref, forces ZMSK)


def ps2_state(g, base=0):
    """GS state LSW1 PS2 uses for the 464-byte record g (g[base+0x16c] = attribute word)."""
    a = struct.unpack_from('<I', g, base + 0x16c)[0]; a2 = struct.unpack_from('<I', g, base + 0x170)[0]
    tex = struct.unpack_from('<i', g, base + 0x1a4)[0]; sp = g[base + 0x1c5]
    nib = a & 15; depth = (a >> 14) & 3; light = (a >> 16) & 3
    s = dict(tex=tex >= 0, abe=nib != 0, blend=PS2_BLEND.get(nib, PS2_BLEND[1]) if nib else 'opaque',
             ate=nib != 0, atst=GS_ATST[(a >> 20) & 7], aref=(a >> 23) & 0xff, afail=('KEEP', 'FB_ONLY', 'ZB_ONLY', 'RGB_ONLY')[a2 & 3],
             ztst='GEQUAL' if depth < 2 else 'ALWAYS', zwrite=depth in (0, 2), light=light,
             lit=light in (0, 1, 3) or (light == 2 and sp == 0x83),   # 0x9x light set: unused by the prelit VU program
             env=light == 1 or (a >> 6) & 3 == 1 or sp == 0x83, uvanim=g[base + 0x1af] != 0, sp=sp,
             alpha=struct.unpack_from('<f', g, base + 0x1a0)[0])
    return s


def psp_state(m, base=0, tex_alpha_fmt=True):
    """GE state BOOT FUN_00037430 builds for the 724-byte record m (m[base+0x270] = attribute word)."""
    a = struct.unpack_from('<I', m, base + 0x270)[0]; tex = struct.unpack_from('<i', m, base + 0x2a8)[0]
    sp = m[base + 0x2c9]; nib = a & 15; depth = (a >> 14) & 3; textured = tex >= 0
    s = dict(tex=textured, sp=sp)
    if sp == 0x83 and not textured:
        s.update(abe=True, blend='Cs*matA+Cd*(1-matA)')
    else:
        s.update(abe=nib in PSP_BLEND, blend=PSP_BLEND.get(nib, 'opaque'))
    ate = nib != 0 and sp not in (0x81, 0x83)
    zmsk = depth in (1, 3)
    s.update(ate=ate, atst='ALWAYS', aref=0)
    if ate:
        code = (a >> 20) & 7
        if not (textured and tex_alpha_fmt): code = 1
        f = PSP_ATST_MAP[code]
        if len(f) > 1:
            s.update(atst=f[0], aref=f[1]); zmsk = zmsk or f[2]
        else:
            r = (a >> 23) & 0xff
            s.update(atst=f[0], aref=0xff if r >= 0x80 else (r * 2 - 1 if r else 0))
    light = (a >> 16) & 3
    if sp == 0x81: light = 2
    s.update(ztst='GEQUAL' if depth < 2 else 'ALWAYS', zwrite=not zmsk, light=light, lit=light != 2,
             nocolour='material colour' if not (a & 0x40000) or sp in (0x81, 0x83) else 'black',
             env=sp in (0x81, 0x83), uvanim=m[base + 0x2b3] != 0,
             alpha=struct.unpack_from('<f', m, base + 0x2a4)[0])
    return s


# ---------------------------------------------------------------- alpha statistics -> Z-write decision
def _passes(func, a, ref):
    return {'NEVER': False, 'ALWAYS': True, 'LESS': a < ref, 'LEQUAL': a <= ref, 'EQUAL': a == ref,
            'GEQUAL': a >= ref, 'GREATER': a > ref, 'NOTEQUAL': a != ref}[func]


def alpha_class(st, func, ref):
    """st = dict(v=(vmin, vmax) PS2-scale vertex alpha or None, t={texel alpha (PS2 scale): count} or None).
    Returns ('all'|'none'|'mixed'|'unknown', fraction of visible texels passing at the top vertex alpha)."""
    if not st or st.get('v') is None: return 'unknown', None
    vmin, vmax = st['v']; T = st.get('t') or {0x80: 1}
    vis = {ta: n for ta, n in T.items() if ta > 0}
    if not vis or vmax <= 0: return 'none', 0.0
    lo = [(ta * vmin) >> 7 for ta in vis]; hi = [(ta * vmax) >> 7 for ta in vis]
    if all(_passes(func, x, ref) for x in lo + hi): return 'all', 1.0
    tot = sum(vis.values()); ok = sum(n for ta, n in vis.items() if _passes(func, (ta * vmax) >> 7, ref))
    if ok == 0 and not any(_passes(func, x, ref) for x in lo): return 'none', 0.0
    return 'mixed', ok / tot


def fix_attrib(g, st=None):
    """-> (attrib, a2, notes) for the PS2 record g (464 bytes): the attribute word the PSP needs to draw what LSW1's
    PS2 GS state draws. notes = list of short tags (used by the audit)."""
    a = struct.unpack_from('<I', g, 0x16c)[0]; a2 = struct.unpack_from('<I', g, 0x170)[0]
    tex = struct.unpack_from('<i', g, 0x1a4)[0]; sp = g[0x1c5]; notes = []
    nib = a & 15
    if nib >= 10:
        a = (a & ~0xf) | 1; notes.append('blend%d->1' % nib)
    elif nib == 5:
        a = (a & ~0xf) | 1; notes.append('blend5->1')
    elif nib == 4:
        a = (a & ~0xf) | 2; notes.append('blend4->2~')
    if sp == 0x81 and (a >> 16) & 3 == 1:
        a = (a & ~0x30000) | 0x20000; notes.append('light1->2(0x81)')
    if a & 15:                                         # PS2 alpha test is on (ATE = ABE)
        atst = (a >> 20) & 7; ref = (a >> 23) & 0xff; afail = a2 & 3
        if atst == 0 and afail in (0, 2):               # NEVER, failing pixels write nothing visible
            if tex >= 0:
                a = (a & ~(0x7 << 20) & ~(0xff << 23)) | (2 << 20); notes.append('never->less0')
            else:
                notes.append('never(drop parts)')
            a |= 0x4000                                 # and no Z write (ZB_ONLY would write Z: not on PSP)
        elif afail in (1, 3) and st and st.get('split') == 'A':
            notes.append('split:A')                     # PS2 test as is + depth write: the passing pixels
        elif afail in (1, 3) and st and st.get('split') == 'B':
            comp = {2: 5, 5: 2, 3: 6, 6: 3}[atst]       # complementary GS test: the failing pixels, no depth write
            a = (a & ~(0x7 << 20)) | (comp << 20) | 0x4000
            notes.append('split:B')
        elif afail in (1, 3) and atst != 1:
            func = GS_ATST[atst]
            cls, frac = alpha_class(st, func, ref)
            keep_z = cls == 'all' or (cls in ('mixed', 'unknown') and (frac is None or frac >= 0.5))
            if os.environ.get('MS_AFAIL_NONE') == 'zwrite': keep_z = keep_z or cls == 'none'
            if cls == 'all':
                notes.append('afail:all-pass')
            else:
                a = (a & ~(0x7 << 20)) | (1 << 20)      # ALWAYS (PSP: GREATER 4 = PS2 alpha > ~2/128)
                if not keep_z: a |= 0x4000              # depth mode 0->1 / 2->3: no Z write
                notes.append('afail:%s->always%s' % (cls, '' if keep_z else '+noz'))
    return a, a2, notes


def convert(chunk, file_off=0, stats=None):
    """stats: optional list (per material index) of dicts for alpha_class (gen_disp._matfix_stats)."""
    n = struct.unpack_from('<I', chunk, 8)[0]
    out = bytearray(chunk[:16])
    fix = os.environ.get('MS_MATFIX', '1') == '1'
    convert.notes = []
    for i in range(n):
        g = chunk[16 + i * PS2:16 + (i + 1) * PS2]; m = bytearray(PSP)
        m[0x25c:0x2d4] = g[0x158:0x1d0]
        v = struct.unpack_from('<I', g, 0x168)[0]; struct.pack_into('<i', m, 0x26c, -1 if v == 0 else v - 1)
        c = struct.unpack_from('<3f', g, 0x180)
        if all(abs(x - 0.5) < 1e-6 for x in c): struct.pack_into('<3f', m, 0x284, 1.0, 1.0, 1.0)
        if fix:
            a, a2, nt = fix_attrib(g, stats[i] if stats and i < len(stats) else None)
            struct.pack_into('<II', m, 0x270, a, a2); convert.notes.append(nt)
        if os.environ.get('MS_UNTEX_A') and struct.unpack_from('<i', g, 0x1a4)[0] < 0:
            struct.pack_into('<f', m, 0x290, float(os.environ['MS_UNTEX_A']))
        if os.environ.get('MS_UNTEX_FLAG') and struct.unpack_from('<i', g, 0x1a4)[0] < 0:
            m[0x270] &= ~int(os.environ['MS_UNTEX_FLAG'], 0) & 0xff
        out += m
    out += bytes((-(file_off + len(out))) % 16)
    struct.pack_into('<I', out, 4, len(out))
    return bytes(out)
