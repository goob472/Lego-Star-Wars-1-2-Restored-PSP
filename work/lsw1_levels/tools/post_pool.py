r"""Post patch: bigger level memory pool for LSW1 levels.

Why: LSW2 sizes its level pool with the constant 0x559999 (gp-0x68f4 = 0x25bf74), read only at 0xf47a0 (end =
base + size -> 0x25c0a8, the a1 limit given to the scene loader 0x31650) and 0xf4874 (pool clear). The second heap
starts at that end (0x25c0ac/0x25c0b0) and runs to 0x25c0b4. LSW1's podrace level already loads 0x56d618 bytes
(81 KB past the end: measured 2026-12-08, cur 0x98a5b10 > end 0x9891e91), so the start of the second heap overlapped
the tail of the level's scenes, and LSW1's vehicle_things (LAP banner) could not load at all (crash).
Measured: second heap use in the podrace ~2.6 MB of ~40 MB (data 0x9891e91..0x9b20000, zero above).

Patch: the size word only (both readers stay as they are). Every word is verified against the original.

usage: python work/lsw1_levels/tools/post_pool.py BOOT.BIN EBOOT.BIN     (in place)
       python work/lsw1_levels/tools/post_pool.py --check FILE
"""
import sys, struct

OFF_DATA = 0x70                      # data segment: file offset = vaddr + 0x70
SIZE_ADDR, OLD, NEW = 0x25bf74, 0x559999, 0x859999   # +3 MB


def patch(path, check):
    B = bytearray(open(path, 'rb').read())
    w = struct.unpack_from('<I', B, SIZE_ADDR + OFF_DATA)[0]
    if w not in (OLD, NEW): sys.exit('%s: 0x%x is %08x, expected %08x or %08x: not patched' % (path, SIZE_ADDR, w, OLD, NEW))
    if check:
        print('%s: level pool size %s' % (path, 'present' if w == NEW else 'MISSING')); return w == NEW
    if w == OLD:
        struct.pack_into('<I', B, SIZE_ADDR + OFF_DATA, NEW); open(path, 'wb').write(B)
    print('%s: level pool size 0x%x -> 0x%x: %s' % (path, OLD, NEW, 'patched' if w == OLD else 'already patched'))
    return True


if __name__ == '__main__':
    args = sys.argv[1:]; chk = '--check' in args
    files = [x for x in args if x != '--check']
    if not files: sys.exit(__doc__)
    sys.exit(0 if all([patch(f, chk) for f in files]) else 1)
