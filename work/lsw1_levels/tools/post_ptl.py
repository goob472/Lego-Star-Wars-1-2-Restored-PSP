r"""Post patch: particle types with a particle count of 0 keep the file's emit interval (ported from
LSW1-PSP/tools/install_lsw1_levels.py ptl_zero_count_fix, which the old port applied in patch_boot; notes/B.md
lists patch_boot as not used, so this fix was lost).

Why: LSW1's negotiations_a/b .ptl define sound-only particle types (PlasmaSFX, Copy161) with count 0. LSW2's
particle-type loader (BOOT 0x98e50) sets interval = min(interval, 1 / count) = +inf; the emitter timer wrap
0x6b37c then runs `while (t > limit) t -= interval` on inf/NaN forever. Seen 2026-12-07: user_main spinning at
0x6b4a8 while Negotiations_B (area 200) starts (record 122 "PlasmaSFX", +0x1c = inf).

Patch (BOOT 0x98e5c..0x98e78): beq a0(count),zero -> skip; otherwise the original min(interval, 1/count).
Every word is verified against the original (or the patched value); already patched files are left alone.

usage: python work/lsw1_levels/tools/post_ptl.py BOOT.BIN EBOOT.BIN     (in place)
       python work/lsw1_levels/tools/post_ptl.py --check FILE
"""
import sys, struct

OFF = 0x74
FIX = {   # addr: (original, patched)
    0x98e5c: (0xc60c001c, 0x10800008),   # lwc1 f12,0x1c(s0)  -> beq a0,zero,0x98e80 (count 0: keep the file's interval)
    0x98e60: (0x46806b60, 0xc60c001c),   # cvt.s.w f13,f13    -> lwc1 f12,0x1c(s0)   (delay slot)
    0x98e64: (0x460da383, 0x46806b60),   # div.s f14,f20,f13  -> cvt.s.w f13,f13
    0x98e68: (0x460e603c, 0x460da383),   # c.lt f12,f14       -> div.s f14,f20,f13
    0x98e6c: (0x00000000, 0x460e603c),   # nop                -> c.lt f12,f14
    0x98e70: (0x45000003, 0x00000000),   # bc1f 0x98e80       -> nop
    0x98e74: (0x00000000, 0x45030001),   # nop                -> bc1tl 0x98e7c
    0x98e78: (0x460da303, 0x46007306),   # div.s f12,f20,f13  -> mov.s f12,f14 (likely slot); 0x98e7c swc1 f12,0x1c(s0)
}


def patch(path, check):
    B = bytearray(open(path, 'rb').read()); todo = done = 0
    for a, (old, new) in FIX.items():
        w = struct.unpack_from('<I', B, OFF + a)[0]
        if w == new: done += 1; continue
        if w != old: sys.exit('%s: 0x%x is %08x, expected %08x or %08x: not patched' % (path, a, w, old, new))
        todo += 1
    if done and todo: sys.exit('%s: partly patched (%d of %d words): not patched' % (path, done, len(FIX)))
    if check:
        print('%s: particle count-0 fix %s' % (path, 'present' if done == len(FIX) else 'MISSING')); return done == len(FIX)
    if todo:
        for a, (old, new) in FIX.items(): struct.pack_into('<I', B, OFF + a, new)
        open(path, 'wb').write(B)
    print('%s: particle count-0 fix: %s' % (path, '%d words patched' % todo if todo else 'already patched'))
    return True


if __name__ == '__main__':
    args = sys.argv[1:]; chk = '--check' in args
    files = [x for x in args if x != '--check']
    if not files: sys.exit(__doc__)
    ok = all([patch(f, chk) for f in files])
    sys.exit(0 if ok else 1)
