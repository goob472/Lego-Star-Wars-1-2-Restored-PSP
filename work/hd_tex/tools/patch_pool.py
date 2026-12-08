r"""patch_pool.py - HD build only: enlarge the fixed character pool so HD character textures don't shrink the
Cantina crowd (the owner's choice, 2026-12-07).

The game reserves a fixed character pool of 0x559999 bytes (data word at gp-0x68f4 = vaddr 0x25bf74, read at
level init by BOOT 0xf4744). It is a plain data value read once per init, so this is a one-time data change with
no runtime cost. The area arenas get half each of what is left, so each gives up half the increase (~20 MB each
with extra memory on, so that is harmless).

  python patch_pool.py EBOOT_IN EBOOT_OUT --ratio R     (new size = old size * R, R from build_hd.py)
"""
import argparse, struct, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), 'tools'))
import pspelf

VADDR, STOCK = 0x25bf74, 0x559999


def file_offset(d, va):
    for p in pspelf.parse(d)['ph']:
        if p['type'] == 1 and p['vaddr'] <= va < p['vaddr'] + p['filesz']:
            return p['off'] + va - p['vaddr']
    raise ValueError('vaddr not in file')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('--ratio', type=float, required=True)
    a = ap.parse_args(); d = bytearray(open(a.src, 'rb').read()); off = file_offset(d, VADDR)
    cur = struct.unpack_from('<I', d, off)[0]
    if cur != STOCK: sys.exit('unexpected pool size 0x%x at file offset 0x%x (expected 0x%x)' % (cur, off, STOCK))
    new = (int(STOCK * a.ratio) + 15) & ~15
    struct.pack_into('<I', d, off, new); open(a.dst, 'wb').write(d)
    print('character pool 0x%x -> 0x%x (+%d bytes) at file offset 0x%x' % (cur, new, new - cur, off))


if __name__ == '__main__':
    main()
