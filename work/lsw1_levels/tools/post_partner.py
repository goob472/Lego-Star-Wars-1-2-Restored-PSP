r"""Post patch: AI partner follows correctly after an in-area teleport door (ported from LSW1-PSP/tools/
install_lsw1_levels.py partner_follow_fix, which the old LSW1 port applied in patch_boot; the new pipeline lost it).

Why: each character's nav tracker keeps a "reachable spot" at obj+0x40c (BOOT 0xd72e8): its own position when
inside the current path node's radius, else a point clamped onto that node. The node only advances to linked
neighbours, so a door that teleports within the same area (Dexter's Diner episode doors, as in LSW1's hub) leaves
the node behind, the spot pins to it, and the partner's FollowPlayer (0xdb124) copies it as its target: the partner
runs at a wall. LSW2 has no such doors, so stock levels never hit it.

Patch: the three clamp blocks are rewritten in place (same instruction count): if the distance to the node is over
4.0 the node is stale -> take the "use the real position" path; otherwise the original clamp. Every word is verified
against the original (or the patched value); an already patched file is left alone.

usage: python work/lsw1_levels/tools/post_partner.py BOOT.BIN EBOOT.BIN     (in place)
       python work/lsw1_levels/tools/post_partner.py --check FILE
"""
import sys, struct

OFF = 0x74


def _clamp_patch(N, S, R, D, Nd, P, orig):
    """N = the FPU-hazard nop before its bc1t, S = clamp start, R/D = radius/distance FP regs, Nd = node base GPR,
    P = the "use the player's position" path, orig = LSW2 words S..S+0x34."""
    fop = lambda fn, fd, fs, ft: 0x46000000 | ft << 16 | fs << 11 | fd << 6 | fn
    lwc1 = lambda ft, off, base: 0xC4000000 | base << 21 | ft << 16 | off
    swc1 = lambda ft, off, base: 0xE4000000 | base << 21 | ft << 16 | off
    new = [0x44817000,                                    # mtc1  at, f14
           lwc1(12, 0x1c, 29),                            # lwc1  f12, 0x1c(sp)
           0x46000000 | D << 16 | 14 << 11 | 0x3C,        # c.lt.s f14, D   (4.0 < distance)
           lwc1(13, 0x24, 29),                            # lwc1  f13, 0x24(sp)
           0x45010000 | (((P - (S + 0x14)) >> 2) & 0xffff),  # bc1t P
           fop(3, 14, R, D),                              # div.s f14, R, D (delay slot, harmless)
           fop(2, 12, 12, 14), fop(2, 13, 13, 14),        # mul.s f12/f13 by radius/distance
           lwc1(14, 4, Nd), fop(0, 12, 12, 14), swc1(12, 0x154, 17),
           lwc1(14, 0xc, Nd), fop(0, 13, 13, 14), swc1(13, 0x15c, 17)]
    d = {N: (0x00000000, 0x3c014080)}                     # nop -> lui at, 0x4080 (4.0f)
    for i, w in enumerate(new): d[S + 4 * i] = (orig[i], w)
    return d


FIX = {}
for _blk in (   # N, S, radius, distance, node reg, player path, LSW2 words
        (0xd7030, 0xd7054, 22, 20, 19, 0xd703c, [0xc7ac001c, 0xc7ad0024, 0x46166302, 0x46146303, 0x46166b42, 0x46146b43,
            0xe62c0154, 0xc66e0004, 0x460e6300, 0xe62c0154, 0xe62d015c, 0xc66c000c, 0x460c6b00, 0xe62c015c]),
        (0xd72ec, 0xd7310, 22, 28, 19, 0xd72f8, [0xc7ac001c, 0xc7ad0024, 0x46166302, 0x461c6303, 0x46166b42, 0x461c6b43,
            0xe62c0154, 0xc66e0004, 0x460e6300, 0xe62c0154, 0xe62d015c, 0xc66c000c, 0x460c6b00, 0xe62c015c]),
        (0xd754c, 0xd7570, 24, 22, 23, 0xd7558, [0xc7ac001c, 0xc7ad0024, 0x46186302, 0x46166303, 0x46186b42, 0x46166b43,
            0xe62c0154, 0xc6ee0004, 0x460e6300, 0xe62c0154, 0xe62d015c, 0xc6ec000c, 0x460c6b00, 0xe62c015c])):
    FIX.update(_clamp_patch(*_blk))


def patch(path, check):
    B = bytearray(open(path, 'rb').read()); todo = done = 0
    for a, (old, new) in FIX.items():
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if w == new: done += 1; continue
        if w != old: sys.exit('%s: 0x%x is %08x, expected %08x or %08x: not patched' % (path, a, w, old, new))
        todo += 1
    if done and todo: sys.exit('%s: partly patched (%d of %d words): not patched' % (path, done, len(FIX)))
    if check:
        print('%s: partner follow fix %s' % (path, 'present' if done == len(FIX) else 'MISSING')); return done == len(FIX)
    if todo:
        for a, (old, new) in FIX.items(): struct.pack_into('<I', B, OFF + a, new)
        open(path, 'wb').write(B)
    print('%s: partner follow fix: %d words patched now, %d already' % (path, todo, done))
    return True


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    if a[0] == '--check': sys.exit(0 if all([patch(p, True) for p in a[1:]]) else 1)
    for p in a: patch(p, False)
