"""Every object the port's area code looks up (special handles, finds, gizmos, vars, locators) must be found. Derives the list from the source."""
import os, sys, time, struct, re, glob
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, '..', '..', 'tools')); SRC = os.path.join(H, '..', '..', 'src')
txt = {}; decl = {}
for p in glob.glob(SRC + '/lsw1_*.c'):
    t = re.sub(r'/\*.*?\*/', '', open(p, encoding='utf8').read(), flags=re.S); txt[p] = t
    for m in re.finditer(r'^static\s+(?:volatile\s+)?(u32|u8)\s+([^;()=]+);', t, re.M):
        for v in m[2].split(','):
            v = v.strip(); mm = re.match(r'(\*?)\s*(\w+)((?:\[\w+\])*)$', v)
            if not mm: continue
            dims = [int(x) if x.isdigit() else 0 for x in re.findall(r'\[(\w+)\]', mm[3])]
            if m[1] == 'u32' and dims and dims[-1] == 3: decl[mm[2]] = ('h', dims[:-1])
            elif m[1] == 'u8' and mm[1]: decl[mm[2]] = ('p', dims)
def body(t, i):
    j = t.index('{', i); d = 0; k = j
    while True:
        d += (t[k] == '{') - (t[k] == '}'); k += 1
        if not d: return t[j:k]
use = {}
for p, t in txt.items():
    fn = {}
    for m in re.finditer(r'^(?:static )?(?:void|int|s32|u8 \*)\s*\*?(\w+)\([^;{]*\)\s*(?=\{)', t, re.M):
        try: fn[m[1]] = body(t, m.start())
        except Exception: pass
    for n, b in fn.items():
        m = re.match(r'(?:lsw1_a|l1s_|l1p_)(\d+)_(start|init)$', n)
        if not m: continue
        todo = [b]; seen = set()
        while todo:
            x = todo.pop()
            for w in set(re.findall(r'\b\w+\b', x)):
                if w in decl: use.setdefault(int(m[1]), set()).add(w)
                if w in fn and w not in seen and not re.match(r'(lsw1_a|l1s_\d|l1p_\d)', w): seen.add(w); todo.append(fn[w])
if '--list' in sys.argv: print({a: sorted(v) for a, v in sorted(use.items())}); sys.exit()
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
f = C.start(); U = f.read_u32; bad = 0
STRUCT = {266: [('gb_poop_h', 0, 'h'), ('gb_poop_h', 12, 'h'), ('gb_poop', 0, 'p')] + [('gb_cube', 4 * i, 'p') for i in range(12)] + [('gb_gun', 4 * i, 'p') for i in range(8)], 301: [('bb_pop', 0, 'h')], 255: [('fb', k * 12, 'h') for k in range(13)]}
for a in sorted(set(use) | {244, 255, 265, 266}):
    if [x for x in sys.argv[1:] if x.isdigit()] and str(a) not in sys.argv: continue
    try:
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 110 and not (lt.area(f) == a and U(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.3)
        time.sleep(2.5); sc = U(U(lt.CUR_AREA) + 0x144); miss = []; n = 0
        def chk(nm, ad, kind):
            global bad
            v = U(ad); return (v == sc and (U(ad + 4) | U(ad + 8)) != 0) if kind == 'h' else 0x08800000 <= v < 0x0c000000
        for w in sorted(use.get(a, ())):
            if w not in S: miss.append(w + ' (no symbol)'); continue
            kind, dims = decl[w]; cnt = 1
            for d in dims: cnt *= d or 1
            for i in range(cnt):
                n += 1
                if not chk(w, S[w] + i * (12 if kind == 'h' else 4), kind): miss.append('%s[%d]' % (w, i) if dims else w)
        for nm, o, k in STRUCT.get(a, []):
            n += 1
            if not chk(nm, S[nm] + o, k): miss.append('%s+%#x' % (nm, o))
        if a == 244: print('H 244 kc tiles', [sum(1 for i in range(16) if U(S['kc'] + t * 16 * 12 + i * 12) == sc) for t in range(4)], flush=True)
        if a in (265, 266): z = 14 if a == 265 else 8; r = f.read(S['l1v_las'], 20 * z); ok = sum(1 for i in range(z) if struct.unpack_from('<I', r, i * 20 + 8)[0] == sc); n += z; miss += [] if ok == z else ['lasers found %d of %d' % (ok, z)]; print('H raw laser', r[:20].hex())
        print('H raw', [[hex(U(S[w] + 4 * j)) for j in range(3)] for w in sorted(use.get(a, ())) if w in S and decl[w][0] == 'h'][:2], flush=True); print('H', a, 'PASS' if not miss else 'MISSING', n, 'looked up', miss, flush=True)
    except Exception as e: print('H', a, 'EXC', str(e)[:120], flush=True); __import__('killmine').killmine(); f = C.start()
print('H done'); __import__('killmine').killmine()
