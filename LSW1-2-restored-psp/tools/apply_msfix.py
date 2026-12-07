"""Fix the >2 GiB-free Memory Stick save bug in LEGO Star Wars II PSP (ULUS10155) BOOT.BIN/EBOOT.BIN.

The game computes free space as freeClusters * clusterBytes in 32 bits (FUN_0004c98c); on big
sticks it wraps negative, is clamped to 0 KB, and "not enough space" blocks creating a save.
This rewrites 11 words to compute min(freeClusters, 0x3fffff) * (clusterBytes >> 10) - 1 KB,
clamped at 0 (same result as before whenever the old code didn't overflow). See
work/bh_map/spec_msfree.md. File offset = Ghidra vaddr + 0x74 (segment 0).

Usage: python apply_msfix.py FILE [FILE ...]   (patches in place; refuses if old bytes differ;
already-patched files are left alone)
"""
import sys

PATCH = [  # vaddr, old, new
    (0x0004c9ec, "18002401", "83320900"),  # mult t1,a0        -> sra a2,t1,10
    (0x0004ca00, "12200000", "2800a48f"),  # mflo a0           -> lw a0,0x28(sp)
    (0x0004ca04, "feff8424", "4000053c"),  # addiu a0,a0,-2    -> lui a1,0x40
    (0x0004ca08, "04ab84af", "ffffa524"),  # sw a0,-0x54fc(gp) -> addiu a1,a1,-1
    (0x0004ca0c, "01008204", "2b38a400"),  # bltzl a0,..       -> sltu a3,a1,a0
    (0x0004ca10, "04ab80af", "0b20a700"),  # sw zero,..        -> movn a0,a1,a3
    (0x0004ca14, "04ab848f", "18008600"),  # lw a0,..          -> mult a0,a2
    (0x0004ca18, "832a0400", "00000000"),  # sra a1,a0,10      -> nop
    (0x0004ca1c, "822d0500", "12200000"),  # srl a1,a1,22      -> mflo a0
    (0x0004ca20, "21208500", "ffff8424"),  # addu a0,a0,a1     -> addiu a0,a0,-1
    (0x0004ca24, "83220400", "2c208000"),  # sra a0,a0,10      -> max a0,a0,zero
]
OFS = 0x74


def main():
    for path in sys.argv[1:]:
        d = bytearray(open(path, "rb").read())
        cur = [d[a + OFS:a + OFS + 4].hex() for a, _, _ in PATCH]
        if cur == [n for _, _, n in PATCH]:
            print(f"{path}: already patched")
            continue
        bad = [hex(a) for (a, o, _), c in zip(PATCH, cur) if c != o]
        if bad:
            sys.exit(f"{path}: unexpected bytes at {bad}; not patched")
        for a, _, n in PATCH:
            d[a + OFS:a + OFS + 4] = bytes.fromhex(n)
        open(path, "wb").write(d)
        print(f"{path}: memory stick free-space fix applied ({len(PATCH)} words)")


if __name__ == "__main__":
    main()
