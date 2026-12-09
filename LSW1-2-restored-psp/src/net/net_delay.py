"""Instruction patches that go with net_delay.c (OPTIONAL input delay).  Dispatcher case 0 must no longer advance
the ring write index or the pending count: net_delay_feed() does that when it moves a queued packet into the ring.
Usage: python work/net_src/net_delay.py FILE [FILE ...]   (refuses unexpected bytes; idempotent)"""
import sys
OFS = 0x74
PATCH = [(0x00208524, "01008424", "00008424", "case 0: addiu a0,a0,1 -> addiu a0,a0,0 (ring write index)"),
         (0x00208540, "01008424", "00008424", "case 0: addiu a0,a0,1 -> addiu a0,a0,0 (pending count)")]
for path in sys.argv[1:]:
    d = bytearray(open(path, 'rb').read())
    cur = [d[a + OFS:a + OFS + 4].hex() for a, _, _, _ in PATCH]
    if cur == [n for _, _, n, _ in PATCH]: print(f"{path}: already patched"); continue
    if cur != [o for _, o, _, _ in PATCH]: sys.exit(f"{path}: unexpected bytes {cur}; not patched")
    for a, _, n, _ in PATCH: d[a + OFS:a + OFS + 4] = bytes.fromhex(n)
    open(path, 'wb').write(d); print(f"{path}: input-delay patches applied")
