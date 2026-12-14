"""Instruction patch that goes with net_stream.c (co-op input stream): the frame packet no longer goes through the
network manager's reliable channel.  In 0x2077e4 (build + send the frame packet) the manager send `jalr t2` at
0x207914 becomes a nop; net_delay_tx then sends the packet in net_stream.c's datagrams.  The code around the call
only adjusts buffer reference counts, which stay balanced without it (the callee would have taken its own).
Usage: python work/net_src/net_stream.py FILE [FILE ...]   (refuses unexpected bytes; idempotent)"""
import sys
OFS = 0x74
PATCH = [(0x00207914, "09f84001", "00000000", "0x2077e4: jalr t2 (manager send of the frame packet) -> nop")]
for path in sys.argv[1:]:
    d = bytearray(open(path, 'rb').read())
    cur = [d[a + OFS:a + OFS + 4].hex() for a, _, _, _ in PATCH]
    if cur == [n for _, _, n, _ in PATCH]: print(f"{path}: already patched"); continue
    if cur != [o for _, o, _, _ in PATCH]: sys.exit(f"{path}: unexpected bytes {cur}; not patched")
    for a, _, n, _ in PATCH: d[a + OFS:a + OFS + 4] = bytes.fromhex(n)
    open(path, 'wb').write(d); print(f"{path}: input-stream patch applied")
