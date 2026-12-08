r"""patch_lobby.py - HD build only: give the HD build its own co-op lobbies (the owner's choice, 2026-12-07), so an HD
console never joins a game with a normal-build console (their crowd memory differs, which would desync co-op).

Data-only change to a copy of the final EBOOT:
  "STARWARS" (stock ad-hoc group, used with Co-op Input Delay Off)      -> "STARWHD0"
  "STARWDL2" (net_delay.c template, digit replaced by 2/3/4 at runtime)  -> "STARHDL2"
So HD lobbies are STARWHD0 / STARHDL2 / STARHDL3 / STARHDL4, none equal to a normal-build lobby, and the Input
Delay setting still separates players inside the HD build. Each string must occur exactly once or nothing is
written.

  python patch_lobby.py EBOOT_IN EBOOT_OUT
"""
import sys

SWAPS = [(b'STARWARS\x00', b'STARWHD0\x00'), (b'STARWDL2\x00', b'STARHDL2\x00')]


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = bytearray(open(src, 'rb').read())
    for old, new in SWAPS:
        n = d.count(old)
        if n != 1: sys.exit('%r found %d times (expected 1); nothing written' % (old, n))
        i = d.index(old); d[i:i + len(new)] = new
        print('0x%06x %s -> %s' % (i, old[:-1].decode(), new[:-1].decode()))
    open(dst, 'wb').write(d)


if __name__ == '__main__':
    main()
