"""LSW2 Mac (i386 slice, ext/lsw2mac/game_i386.bin) helpers: symbols, disassembly, callers.
macdis.py dis <name|hex>      disassemble one function (calls/data refs annotated with symbol names)
macdis.py callers <name>      functions that call it
macdis.py find <substring>    symbols containing it"""
import json, struct, sys, bisect
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
BIN = 'ext/lsw2mac/game_i386.bin'
b = open(BIN, 'rb').read()
ncmds = struct.unpack_from('<I', b, 16)[0]; o = 28; SECS = {}
for _ in range(ncmds):
    cmd, cs = struct.unpack_from('<II', b, o)
    if cmd == 1:
        nsec = struct.unpack_from('<I', b, o + 48)[0]
        for k in range(nsec):
            p = o + 56 + 68 * k; sn = b[p:p + 16].rstrip(b'\0').decode(); addr, size, off = struct.unpack_from('<III', b, p + 32)
            SECS[sn if sn not in SECS else sn + '2'] = (addr, size, off)
    o += cs
TA, TS, TO = SECS['__text']
SYMS = json.load(open('ext/lsw2mac/lsw2mac_syms.json'))
NAME = {}
for n, v, s in SYMS:
    if not n.endswith('.eh'): NAME.setdefault(v, n)
FN = sorted(v for v in NAME if TA <= v < TA + TS)
ADDR = {n: v for v, n in NAME.items()}
md = Cs(CS_ARCH_X86, CS_MODE_32)


def bounds(v):
    i = bisect.bisect_right(FN, v) - 1
    return FN[i], (FN[i + 1] if i + 1 < len(FN) else TA + TS)


def insns(v):
    s, e = bounds(v)
    return list(md.disasm(b[TO + s - TA:TO + e - TA], s))


def cstr(a):
    for sec in ('__cstring',):
        sa, ss, so = SECS[sec]
        if sa <= a < sa + ss:
            q = so + a - sa; return b[q:b.index(b'\0', q)].decode('latin1')


def ann(op):
    out = []
    for t in op.replace('[', ' ').replace(']', ' ').replace(',', ' ').split():
        if t.startswith('0x'):
            a = int(t, 16)
            if a in NAME: out.append(NAME[a])
            elif cstr(a) is not None: out.append(repr(cstr(a))[:60])
    return ' '.join(out)


def dis(v):
    for i in insns(v):
        a = ann(i.op_str)
        print('%x  %-6s %-40s %s' % (i.address, i.mnemonic, i.op_str, a))


def callers(v):
    res = set()
    for f in FN:
        e = bounds(f)[1]
        for i in md.disasm(b[TO + f - TA:TO + e - TA], f):
            if i.mnemonic in ('call', 'jmp') and i.op_str.startswith('0x') and int(i.op_str, 16) == v: res.add(NAME[f])
    return sorted(res)


if __name__ == '__main__':
    c, a = sys.argv[1], sys.argv[2]
    v = ADDR.get(a) or ADDR.get('_' + a) or (int(a, 16) if all(ch in '0123456789abcdefx' for ch in a.lower()) else None)
    if c == 'dis': dis(v)
    elif c == 'callers': print('\n'.join(callers(v)))
    elif c == 'find': print('\n'.join(sorted(n for n in ADDR if a.lower() in n.lower())))
