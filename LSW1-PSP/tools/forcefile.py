"""LSW1 Force-object files (.for, versions 0xb..0x12) -> LSW2 PSP format (version 6).

LSW2's loader (BOOT 0x1ac1d0) refuses any .for newer than version 6, so LSW1 files load no Force objects at all.

LSW1 record (reader SLUS 0x2b7d80; fields gated by version):
  name[20] i32 type  i32 group | v2: f f | v3: u8*5 f*3 i32 studs u8 | v4: f | v5: u8*4 | v6: u8 | v7: u8*2
  | v0xe: u8 | v0xf: u8*2 | v0x10: u8*2 | v0xa: f*3 | v0xb: f | v0xc: u8 | v0xd: f | v0x11: f | v0x12: u8
LSW2 v6 record (91 bytes): name[20] i32 typemask  i32 group  f f  i32 studs  u8  u8*16 flag bits  f*7  u8  f  u8

Type and flag mapping taken from the LSW1 levels LSW2 ships in both formats (Maul, Dooku, Vader: 339 name-matched
records) and from LSW2's own object names for the types those levels lack.
"""
import math, re, struct

# LSW1 type -> (LSW2 type mask, 16 flag bytes); flag templates are the ones LSW2 uses for that type.
TYPES = {
    0:  (0x0004, (0, 0, 0, 1, 0, 1, 0, 1)),        # thrown projectiles
    5:  (0x0002, (1, 0, 0, 0, 0, 0, 1, 1)),        # wobble / animate (plants, salt & pepper, switches)
    8:  (0x0001, (1, 0, 0, 0, 0, 0, 1, 1, 0, 1)),  # build piles
    9:  (0x0400, (1, 0, 0, 0, 0, 0, 1, 1)),        # hinged: stools, benches, levers, lids
    10: (0x0040, (1, 0, 0, 0, 0, 0, 0, 1)),        # stacks
    11: (0x0008, (1, 0, 0, 0, 0, 0, 1, 1)),        # lights / targets
    25: (0x1000, (0, 1, 1, 0, 0, 0, 0, 1)),        # lift / move
    26: (0x2000, (1, 0, 0, 0, 0, 0, 0, 1)),        # break apart
}


class _R:
    def __init__(s, d, o): s.d, s.o = d, o
    def _u(s, fmt, n):
        v = struct.unpack_from(fmt, s.d, s.o)[0]; s.o += n; return v
    def i(s): return s._u('<i', 4)
    def f(s): return s._u('<f', 4)
    def b(s): return s._u('<B', 1)


def read_lsw1(d):
    v, n = struct.unpack_from('<2I', d, 0); r = _R(d, 8); out = []
    for _ in range(n):
        e = dict(name=d[r.o:r.o + 20].split(b'\0')[0]); r.o += 20
        e['type'] = r.i(); e['group'] = r.i()
        e['c'] = (r.f(), r.f()) if v >= 2 else (0.0, 0.0)
        e['f3'] = (0.0, 0.4, 0.0); e['studs'] = 0; e['b11'] = 0
        e['eject'] = False; e['dir'] = (0.0, 1.0, 0.0); e['speed'] = 100.0; e['fd'] = 1.0; e['reach'] = 3.0; e['hit'] = (0, 0, 0, 0); e['whole'] = e['aside'] = False
        if v >= 3:
            b5 = [r.b() for _ in range(5)]; e['eject'] = bool(b5[1])   # b5[1]: LSW1 static +20 bit 0x2, meaning unknown; not a flight or blow-up (#26)
            e['aside'] = b5[4] == 1          # static +20 bit 0x200 (0x2b7f9c): not counted for the glow (0x282f64)
            e['f3'] = (r.f(), r.f(), r.f()); e['studs'] = r.i(); r.b()
        if v >= 4: e['reach'] = r.f()   # Force reach, static +44 (0x2b805c-0x2b80cc), default 3.0: live +100 = its square
        if v >= 5: e['hit'] = tuple(r.b() for _ in range(4))   # Force / melee / shot / thrown (static +52, 0x2b5df0)
        if v >= 6: r.b()
        if v >= 7: r.b(); r.b()
        if v >= 0xe: e['skipray'] = r.b() == 1   # static +52 bit 0x80 (0x2b82a0): no line-of-sight test, see convert
        if v >= 0xf: r.b(); r.b()
        if v >= 0x10: e['whole'] = r.b() == 1; r.b()   # static +20 bit 0x4000 (0x2b83a0): the glow goes to the middle of the whole pile (0x282fd0)
        if v >= 0xa: e['dir'] = (r.f(), r.f(), r.f())
        if v >= 0xb: e['speed'] = r.f()   # static +48 (0x2b847c), default 100.0: LSW1's reach for type 26 (chooser 0x27f4f0) -> static +40 (T26_DEFAULT)
        if v >= 0xc: e['b11'] = r.b()
        if v >= 0xd: e['fd'] = r.f()     # build piles: 1.0 normal; 0.0 = starts built, blown apart by the Force
        if v >= 0x11: r.f()
        if v >= 0x12: r.b()
        out.append(e)
    if r.o > len(d): raise   # v0xb/0xc files may carry 192 unused trailing bytes ValueError('LSW1 .for v%d: parsed %d of %d bytes' % (v, r.o, len(d)))
    return out


# fd 0.0 also marks obstacle-driven piles that are built later (Negotiations A arm_*, chain 2 phase 2), so the
# door groups are named: the obstacle chain "firstdoor" phase 1 (terr_cube + form*), phase 2 auto_start = falling
# pieces + NegA_DoorExpl, phase 3 = pick* build piles.
SMASH_NAMES = {b'form'}


def smash_groups(recs):
    """LSW1 pre-built piles (type 8, fd 0.0) named in SMASH_NAMES -> {group: (master, rest)}. The pieces stay an
    LSW2 build group (they jitter under the Force, and finishing the group finishes the obstacle phase that holds
    them, which clears the doorway); convert() also sets flag char 15 on every piece so each one blows up (hides)
    when done, and blowups() gives the master a blowup record for the explosion."""
    g = {}
    for e in recs:
        if e['type'] == 8 and e['fd'] == 0.0: g.setdefault(e['group'], []).append(e)
    out = {}
    for k, es in g.items():
        m = min(es, key=lambda e: (len(e['name']), e['name']))
        if m['name'].lower() in SMASH_NAMES: out[k] = (m, [e for e in es if e is not m])
    return out


def mixed_parts(recs):
    """Build-pile parts (type 8) with no LSW1 hit kind in a group where some part is Force-able (Force or thrown)
    -> {id(record)}: LSW1 leaves them out of the Force choice and the glow's centre (#28)."""
    g = {}
    for e in recs:
        if e['type'] == 8: g.setdefault(e['group'], []).append(e)
    return {id(e) for es in g.values() if any(x['hit'][0] or x['hit'][3] for x in es) for e in es if not any(e['hit'])}


# Flag bytes set per area and record (LSW1 area name -> {name: {byte: value}}), after the generic mapping below.
# maul_a engine_1b / engine_2b: darthmaul.scp picks them up with UseForce "throwable" "name=engine_1b" / "engine_2b".
# LSW2 throws only records with flag bytes 3 and 5 (static bits 0x8 / 0x20, the thrown-projectile pair of TYPES[0]):
# without them UseForce still picks the part but grabs it as an ordinary Force object, which holds the user in place
# (character update 0x171d6c skips movement while the Force target lacks either bit). LSW1 marks
# them with its fourth hit byte, which LSW1 also sets on many dark-side objects no script throws (Rescue flower tubs,
# Jedi_B dark platforms, Dooku_C crane_top), so it is not mapped in general. TT's own PSP Maul_A sets 3 and 5 on exactly
# these two records. Without them Maul kept jumping back to his throw spot and the fight stopped (#117).
FLAG_SET = {'maul_a': {b'engine_1b': {3: 1, 5: 1}, b'engine_2b': {3: 1, 5: 1}}}
# Force reach. LSW1's chooser (0x27f4f0-0x27f548) lets a player Force an object while the 3D distance from the player to
# the object is under its reach: live +100 = square of static +44 (the v4 float, clamped 0.25..100 at 0x2af25c), or
# static +48 squared (the v0xb float) for type 26. The PSP's chooser (0x172080-0x1720dc) tests live +104 = square of
# static +36 (setup 0x1a1cdc), or static +40 squared for type mask 0x2000 (= LSW1 type 26). The two measure to different
# points on the object (LSW1 +188, built from the bounds at 0x2af1e8; the PSP +108, LSW1's +104), so LSW1's small reaches
# (0.3-1.0 on torches, handles, lids that must be Forced) could leave an object out of reach on the PSP. Both floats used
# to be 3.0 / 10.0 on every record, which lost LSW1's longer reaches: Maul_A's bridge pile (4.8-5.3) could not be built
# from across its gap (#117). So +36 = max(LSW1 reach, 3.0): only reaches longer than the old 3.0 are taken from LSW1
# (Maul_A bridge_d / mid, Retake_B form_a*, Kamino_C turrets, Factory_B mini_tube, ...). +40 keeps 10.0 (TT's value for
# LSW1's 100 default) except on type 26 (T26_DEFAULT). FLOAT_SET: TT's own hand-tuned value where it matters for a level we convert.
FLOAT_SET = {'maul_a': {b'bridge_d2': (6.0732421875, 8.9453125)}}
# Type 26 (mask 0x2000) starts by itself: both Force choosers start it, button or not, as soon as the player is within its
# reach (LSW1 0x27f4f0-0x27f57c sets +0x20 |= 0x1002; PSP 0x172084-0x1721a4, called from the Jedi update 0x185ce8, sets
# |= 0x2, then 0x1a4bdc finishes it after its timer). That reach is LSW1's v0xb float squared and the PSP's static +40
# squared. +40 was 10.0 on every record, so a trigger LSW1 gives a short reach went off from 10 away: the Vader_B walkway
# plates (dummy_boob4/8/10/12, reach 1.2-1.8) all fell into the lava within about 20 s of the start, wherever the players
# were, and the way to the steam puzzle was gone (#168). Mines, podrace posts, Cruiser_D and Gunship_A triggers lost theirs
# the same way. LSW1's reach is kept; its default (100, and the 90+ values that stand for it) stays 10.0, as in TT's own
# conversions of Vader A/B/C, where every 100 is 10.0 and every shorter reach stays near LSW1's.
T26_DEFAULT = 90.0


def convert(d, area=None):
    """LSW1 .for bytes -> LSW2 v6 bytes. Files already at version <= 6 are returned unchanged.
    area: the LSW1 area name, for the FLAG_SET / FLOAT_SET overrides."""
    if len(d) < 8 or struct.unpack_from('<I', d, 0)[0] <= 6: return d, 0
    allr = read_lsw1(d)
    smash = {id(e) for m, es in smash_groups(allr).values() for e in [m] + es}
    mixed = mixed_parts(allr)
    recs = [e for e in allr if e['type'] in TYPES]
    out = bytearray(struct.pack('<2I', 6, len(recs)))
    for e in recs:
        mask, tpl = TYPES[e['type']]
        bits = bytearray(16); bits[:len(tpl)] = bytes(tpl)
        if mask == 0x0002: bits[12] = 1 if e['b11'] else 0
        # what may finish it: LSW1's byte per kind (Force, melee hit, shot) is the static +52 bit that 0x2b5df0 (hits:
        # shot 0x23bf00, melee 0x27c8d0) tests; TT's conversions of the LSW1 levels LSW2 ships mostly copy them to flag
        # bytes 0-2 (Dooku_C blaster targets 0,0,1: shot only, Force byte 6 clear). Records naming no hit kind keep the
        # template (TT keeps all-zero build piles Force-able; Retake_F's Force-only type-25 chairs stay hittable rather
        # than inert). Type 26 stays Force-able: LSW1's Force chooser takes it whatever the bytes say (0x27e6b0).
        # #40: Escape from Naboo's exit-gate target and the other shot-only targets of Rescue_A/B/C and Gungan_A.
        h = e['hit']
        # flag byte 6 -> static+0xc bit 0x40: no line-of-sight test. Both choosers refuse a Force object when a ray from the
        # character to it meets anything else (PSP 0x172368-0x1723ec, LSW1 0x27f6f8-0x27f778), unless this bit (LSW1: static
        # +52 bit 0x80, its v0xe byte) says to skip it. The templates set it by type, much as TT's conversions do for switches
        # and build piles, so almost nothing stood in the way: Temple_C's levers switch_2 / switch_5 worked through their red force fields (#167). LSW1's
        # byte is taken instead: off on those levers, on for the wall panels beside them.
        bits[6] = int(e.get('skipray', False))
        if h[1] or h[2]:
            bits[1] = 1 if h[1] else 0; bits[2] = 1 if h[2] else 0
            if not h[0] and e['type'] != 26: bits[0] = 0
        # #28: a build-group part LSW1 marks with no hit kind while other parts of its group are Force-able (hidden
        # terrain cubes, collision pieces, some loose bricks) is not a Force part in LSW1: its chooser (0x27f41c)
        # skips it and its Force glow (0x282f54) leaves it out of the group's centre. LSW2's group centre 0x168c04
        # counts every part with flag bit 0x1 or 0x8, so with the template's bit the glow sat between the pile and
        # those parts (Negotiations C: up to 1.2 off the hangar gates). Byte 0 clear, following LSW1: TT's own
        # conversions did so only for Maul_A's bridge_d1/d3 and truck_bod and kept the bit on such parts elsewhere
        # (Maul_B/E, Vader_A/B). The group still builds from its other parts.
        if id(e) in mixed: bits[0] = 0
        # #159: where the glow of a build pile goes. LSW1 lights the middle of the whole pile only if a part it counts has
        # its v0x10 byte (51 of its 236 piles have the byte, 47 on a counted part); else the glow is on the piece the Force is
        # aimed at (0x2832a4). Byte 9 -> static +0xc bit 0x200 says the same on the PSP (0x168f1c, its only reader). Byte 11 ->
        # 0x800 = LSW1's fifth v3 byte: a part that is not counted (0x168e18 = LSW1 0x282f64) and that the Force cannot be
        # aimed at (chooser 0x171fec = LSW1 0x27f468), so only the other parts are targets, in many piles just the handle.
        # TT's Dooku_B has both bytes. The template sets byte 9 always, so a pile with loose bricks far away got its glow in between: Grievous_A's
        # rubble has eight parts 2-3.4 below the platform and glowed under it (y -1.33). src/lsw1_fsparkle.c l1fs_rule:
        # 0x168c04 needs help for piles without byte 9.
        # Both choosers test the fifth v3 byte whatever the type. Outside the piles three records have it: Maul_E's wallpanel_a2
        # and wallpanelx_a2, Factory_B's mini_tube.
        if mask == 0x0001: bits[9] = int(e['whole'])
        bits[11] = int(e['aside'])
        # flag byte 15 -> static+0xc bit 0x8000: FinishForceObject calls BlowUpForceObject (hide, studs, and the
        # area .txt blowup_start record if any). Smash pieces blow up. LSW1's b5[1] (static +20 bit 0x2, read here
        # as 'eject') is not a blow-up: build piles, lifts and lights carry it too, TT's conversions keep such
        # records (Maul_A light_a1: no flag 15), and the Negotiations wall vents it marks tilt open and stay (#26).
        if id(e) in smash: bits[15] = 1
        # flag byte 7 -> static+0xc bit 0x80, read only by AddForcePickups: set = random coin types
        # (GetRandomCoinType, many small studs, like the PS2), clear = greedy largest-first (fewest stud objects)
        bits[7] = 0
        for k, v in FLAG_SET.get((area or '').lower(), {}).get(e['name'].lower(), {}).items(): bits[k] = v
        group = -1
        if mask == 0x0001: group = (e['group'] if e['group'] >= 0 else 0) + 8   # LSW2 build groups start at 8
        elif mask == 0x0040: group = max(e['group'], 0)
        c0 = 0.0 if mask == 0x2000 else e['f3'][1]
        studs = max(0, min(e['studs'], 9990)) // 10 * 10
        out += e['name'][:19].ljust(20, b'\0')
        out += struct.pack('<ii2fiB', mask, group, c0, e['f3'][2], studs, 0) + bytes(bits)
        # the seven floats land at static +36, +40, +56, +44, +48, +52, +60 (loader BOOT 0x1ac77c-0x1ac7f0); +44..+52 is
        # the direction AddForcePickups (0x1a16ec -> AddPickups 0x1d2b10 -> rand_vel 0x1110b8) throws the studs in, +56
        # its speed (exactly 1.0 = the level's default, gp-18536), and the blow-up 0x1a3338 throws debris along +44 too.
        # LSW1 does the same with its direction (v0xa+, static +56..+64): AddForcePickups 0x2b4060-0x2b40a0 / 0x2b1878
        # -> AddPickups 0x2cea50 -> rand_vel 0x23ecc0, blow-up 0x2b1508-0x2b151c. LSW1's speed (+68 there) is a raw
        # scale (mostly 100), so LSW2's default 1.0 stays; where LSW1's speed is 0 its direction did nothing (the studs
        # just dropped), so (0, 1, 0) stays there (#26). TT's conversions mostly keep (0, 1, 0) or point near LSW1's.
        dx, dy, dz = e['dir']; ln = math.sqrt(dx * dx + dy * dy + dz * dz)
        dx, dy, dz = (dx / ln, dy / ln, dz / ln) if ln > 1e-6 and e['speed'] > 0.0 else (0.0, 1.0, 0.0)
        f0, f1 = min(max(e['reach'], 3.0), 100.0), 10.0
        if mask == 0x2000 and 0.0 < e['speed'] < T26_DEFAULT: f1 = e['speed']
        f0, f1 = FLOAT_SET.get((area or '').lower(), {}).get(e['name'].lower(), (f0, f1))
        out += struct.pack('<7fBfB', f0, f1, 1.0, dx, dy, dz, 0.0, 0, 0.0, 1)
    return bytes(out), len(recs)


def blowups(d, area, txt):
    """blowup_start records (CRLF text) for this area's smash groups (see smash_groups) not already in its .txt:
    the master's gives the explosion (debris EXPLO_01 from stuff/general.ptl, camera shake) and hides
    the other pieces (obj=...,off)."""
    if len(d) < 8 or struct.unpack_from('<I', d, 0)[0] <= 6: return ''
    have = txt.lower()
    out = []
    for m, rest in smash_groups(read_lsw1(d)).values():
        n = m['name'].decode('latin-1')
        if ('force_name="%s"' % n).lower() in have: continue
        out += ['blowup_start', '\tforce_name="%s"' % n, '\tdeb_name="EXPLO_01"', '\tcam_shake']
        # the build group finishes the other pieces without FinishForceObject, so the master hides them
        out += ['\tobj="%s",off' % e['name'].decode('latin-1') for e in rest]
        out += ['blowup_end', '']
    return '\r\n'.join(out)


if __name__ == '__main__':
    import sys
    for p in sys.argv[1:]:
        d = open(p, 'rb').read(); o, n = convert(d); print(p, 'v%d' % d[0], len(d), '->', len(o), n)
