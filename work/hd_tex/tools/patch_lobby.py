r"""patch_lobby.py - HD build only: give the HD build its own co-op lobbies (the owner's choice, 2026-12-07), so an HD
console never joins a game with a normal-build console (their crowd memory differs, which would desync co-op).

Data-only change to a copy of the final EBOOT:
  "STARWARS" (stock ad-hoc group name, unused since the co-op input stream)  -> "STARWHD0"
  "STARWNT0" (net_delay.c template, last letter 0 (Off) or A (Auto) set at runtime by the Co-op Input Delay setting)
                                                                             -> "STARHNT0"
So HD lobbies are STARHNT0 / STARHNTA, none equal to a normal-build lobby, and the Input Delay setting still
separates players inside the HD build. Each string must occur exactly once or nothing is
written.

  python patch_lobby.py EBOOT_IN EBOOT_OUT
"""
import sys

SWAPS = [(b'STARWARS\x00', b'STARWHD0\x00'), (b'STARWNT0\x00', b'STARHNT0\x00')]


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
