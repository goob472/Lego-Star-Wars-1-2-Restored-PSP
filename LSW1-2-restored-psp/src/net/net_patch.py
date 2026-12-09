"""Ad-hoc co-op instruction patches for LEGO Star Wars II PSP (ULUS10155) BOOT.BIN/EBOOT.BIN.

Companion of net_fix.c (which needs inject.py).  These are plain word replacements in segment 0, so they
can run on the original BOOT.BIN or after any inject.py build (inject.py only appends a segment).
File offset = Ghidra vaddr + 0x74.  Refuses to touch a file whose old bytes differ; already-patched files
are left alone.  Same style as tools/apply_msfix.py.

Usage: python work/net_src/net_patch.py FILE [FILE ...]      (patches in place - give it a COPY)
       python work/net_src/net_patch.py --check FILE          (report only)
"""
import struct
import sys

OFS = 0x74


def beq0(src, dst):
    """encode `b dst` (beq zero,zero) placed at src"""
    off = (dst - (src + 4)) // 4
    assert -0x8000 <= off < 0x8000
    return struct.pack('<I', 0x10000000 | (off & 0xffff)).hex()


# vaddr, old bytes (LE hex), new bytes, description
PATCH = [
    # N1 join timeout: game-level join wait in 0x207554 counts calls (~frames); 0x33 (51) -> 0x259 (601).
    (0x002075f0, "33008428", "59028428", "N1 slti a0,a0,0x33 -> slti a0,a0,0x259 (join timeout ~51 -> ~601 frames)"),
    # N1b network manager join retry window in 0xee47c: now+3000 ms -> now+10000 ms (otherwise it still quits at 3 s).
    (0x000ee580, "b80b4424", "10274424", "N1b addiu a0,v0,0xbb8 -> addiu a0,v0,0x2710 (join request window 3 s -> 10 s)"),
    # N2 reliable resend interval in 0xf0fd4: 35 ms -> 100 ms.
    (0x000f100c, "23003426", "64003426", "N2 addiu s4,s1,0x23 -> addiu s4,s1,0x64 (resend every 35 ms -> 100 ms)"),
    # N2b PDP receive queue in 0x553d4 (sceNetAdhocPdpCreate bufsize): 0x5a4 -> 0x2000 bytes.
    (0x00055414, "a4050634", "00200634", "N2b li a2,0x5a4 -> li a2,0x2000 (PDP rx queue 1444 -> 8192 bytes)"),
    # N4 message-pool exhaustion: each sender falls through with `li s0,0` / `li s1,0` and then writes through NULL.
    # Replace that instruction with a branch to the function's own epilogue (the next instruction, now in the
    # delay slot, is a harmless load/store to a static buffer or a register move).  The message is skipped.
    (0x00206d68, "00001034", beq0(0x00206d68, 0x00206e48), "N4 0x206d14 pool empty -> return"),
    (0x00207448, "00001034", beq0(0x00207448, 0x0020753c), "N4 0x2073f4 pool empty -> return"),
    (0x00207844, "00001134", beq0(0x00207844, 0x00207958), "N4 0x2077e4 (input packet) pool empty -> return"),
    (0x00207a8c, "00001034", beq0(0x00207a8c, 0x00207b74), "N4 0x207a38 pool empty -> return"),
    (0x00207bdc, "00001034", beq0(0x00207bdc, 0x00207cc4), "N4 0x207b88 pool empty -> return"),
    (0x00207efc, "00001034", beq0(0x00207efc, 0x0020801c), "N4 0x207ea4 pool empty -> return"),
    (0x00208174, "00001034", beq0(0x00208174, 0x00208250), "N4 0x208120 pool empty -> return"),
    # N4b reliable receive in 0xf1568: all 64 reorder slots busy -> `li a0,0` then `lw a1,0(a0)` (NULL).
    # Branch to the epilogue instead, WITHOUT acking, so the sender keeps resending until a slot frees up.
    (0x000f1824, "00000434", beq0(0x000f1824, 0x000f1888), "N4b 0xf1568 reorder buffer full -> drop unacked"),
]


def main():
    args = sys.argv[1:]
    check = False
    if args and args[0] == '--check':
        check, args = True, args[1:]
    if not args:
        sys.exit(__doc__)
    for path in args:
        d = bytearray(open(path, 'rb').read())
        cur = [d[a + OFS:a + OFS + 4].hex() for a, _, _, _ in PATCH]
        state = ['new' if c == n else 'old' if c == o else 'OTHER' for (a, o, n, _), c in zip(PATCH, cur)]
        if check:
            for (a, o, n, desc), s in zip(PATCH, state):
                print(f"{path}: {a:#010x} {s:5} {desc}")
            continue
        if all(s == 'new' for s in state):
            print(f"{path}: already patched")
            continue
        bad = [hex(a) for (a, _, _, _), s in zip(PATCH, state) if s == 'OTHER']
        if bad:
            sys.exit(f"{path}: unexpected bytes at {bad}; not patched")
        for a, _, n, _ in PATCH:
            d[a + OFS:a + OFS + 4] = bytes.fromhex(n)
        open(path, 'wb').write(d)
        print(f"{path}: ad-hoc network patches applied ({len(PATCH)} words)")


if __name__ == '__main__':
    main()
