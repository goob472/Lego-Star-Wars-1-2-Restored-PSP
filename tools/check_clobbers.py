"""Game functions that do not preserve $s0-$s7/$fp or $f20+ (the PSP compiler allocates registers across calls).
usage: check_clobbers.py asm_dir syms.txt [elf]   prints every symbol whose call tree clobbers a callee-saved register.
With our real.elf only functions that our code really calls (jal, or address taken) are listed."""
import os, re, sys
D = sys.argv[1]; SREG = {'s%d' % i for i in range(8)} | {'s8', 'fp'}; FREG = {'f%d' % i for i in range(20, 32)}
NOWR = re.compile(r'^_?(s[bhw]|sw[lr]|sv\.|swc1|b|j|mtc1|mult|div|madd|msub|mtlo|mthi|c\.|nop|ctc1|cache|sync|mtv|vmt|lv|usv)')
fn = {}
def load(a):
    if a in fn: return fn[a]
    p = os.path.join(D, '%08x.asm' % a)
    if not os.path.exists(p): fn[a] = None; return None
    saved, wr, calls = set(), set(), set()
    for l in open(p, errors='replace'):
        m = re.match(r'[0-9a-f]{8}\s+[0-9a-f]{8}\s+(\S+)\s*(.*)', l)
        if not m: continue
        op, ar = m.group(1).lstrip('_'), m.group(2).strip()
        m2 = re.match(r'(\w+),.*\(sp\)', ar)
        if op in ('sw', 'swc1') and m2 and m2.group(1) in SREG | FREG: saved.add(m2.group(1)); continue
        if op in ('jal', 'j', 'bal') and re.search(r'0x([0-9a-f]+)', ar): calls.add(int(re.search(r'0x([0-9a-f]+)', ar).group(1), 16)); continue
        if op == 'mtc1':
            d = ar.split(',')[-1].strip()
            if d in FREG: wr.add(d)
            continue
        if NOWR.match(op): continue
        d = ar.split(',')[0].strip()
        if d in SREG | FREG: wr.add(d)
    fn[a] = [saved, wr, calls]; return fn[a]
def closure(a):
    seen, st = {}, [a]
    while st:
        x = st.pop()
        if x in seen or load(x) is None: continue
        seen[x] = set(fn[x][1]) - fn[x][0]; st += list(fn[x][2])
    ch = True
    while ch:
        ch = False
        for x in seen:
            n = set(seen[x])
            for c in fn[x][2]:
                if c in seen: n |= seen[c]
            n -= fn[x][0]
            if n != seen[x]: seen[x] = n; ch = True
    return seen.get(a, set())
syms = {}
for l in open(sys.argv[2], errors='replace'):
    t = l.split('#')[0].split()
    if len(t) >= 2:
        for a, b in ((t[0], t[1]), (t[1], t[0])):
            if re.fullmatch(r'(0x)?[0-9a-fA-F]{5,8}', a) and not re.fullmatch(r'(0x)?[0-9a-fA-F]{5,8}', b): syms.setdefault(int(a, 16), []).append(b); break
used = None
if len(sys.argv) > 3:
    import struct
    d = open(sys.argv[3], 'rb').read(); used = set(); hi = {}
    for o in range(0x0, len(d) - 3, 4):
        w = struct.unpack_from('<I', d, o)[0]; op = w >> 26
        if op == 3 or op == 2: used.add((w & 0x3ffffff) << 2)
        elif op == 0xf: hi[(w >> 16) & 31] = (w & 0xffff) << 16
        elif op == 9 and (w >> 21) & 31 in hi: used.add((hi[(w >> 21) & 31] + ((w & 0xffff) ^ 0x8000) - 0x8000) & 0xffffffff)
n = 0
for a in sorted(syms):
    if load(a) is None or (used is not None and a not in used): continue
    n += 1; c = closure(a)
    if c: print('%08x %-28s clobbers %s' % (a, '/'.join(syms[a])[:60], ' '.join(sorted(c))))
print(n, 'functions checked')
