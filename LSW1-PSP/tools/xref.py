"""xref.py <vaddr_hex> ... : code locations in LSW2 BOOT.BIN that build the address with lui + addiu/ori/load/store."""
import struct, sys
B = open('work/lsw2_psp_boot.bin', 'rb').read(); OFF = 0x74
TEXT_END = 0x219170


def xrefs(addr):
    hi = (addr + 0x8000) >> 16; lo = addr & 0xffff; out = []
    for o in range(OFF, OFF + TEXT_END, 4):
        w = struct.unpack_from('<I', B, o)[0]
        op = w >> 26
        if op in (8, 9, 13, 0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2b, 0x31, 0x39) and (w & 0xffff) == lo:
            rs = (w >> 21) & 31
            for k in range(1, 60):
                w2 = struct.unpack_from('<I', B, o - 4 * k)[0]
                if (w2 >> 26) == 15 and (w2 & 0xffff) == hi and ((w2 >> 16) & 31) == rs:
                    out.append(o - OFF); break
    return out


if __name__ == '__main__':
    for a in sys.argv[1:]:
        print(a, [hex(x) for x in xrefs(int(a, 16))])
