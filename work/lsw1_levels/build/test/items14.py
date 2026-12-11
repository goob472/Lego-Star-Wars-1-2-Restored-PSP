"""Items 1-5 in the running game: True Jedi targets, panel flags, obstacle sounds, character numbers and movement values."""
import os, sys, struct, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt; f = C.start()
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
s = lambda a, n=24: f.read(a, n).split(b'\0')[0].decode('latin1') if 0x08800000 < a < 0x0c000000 else hex(a)
T = S['lsw1_level_table']
areas = [int(a) for a in sys.argv[1:]] or [199, 245, 1]
PAR = {'walk': 0xc, 'run': 0x10, 'grav': 0x18, 'jump': 0x28, 'jump2': 0x34, 'dbl': 0x50, 'hover': 0x54}
def vals(i):
    d = f.read_u32(f.read_u32(0x08804000 + 0x25bec8) + 0x20) + i * 0x48; p = f.read_u32(d + 0x20)
    return {k: round(struct.unpack('<f', f.read(p + o, 4))[0], 3) for k, o in PAR.items()}
try:
    for l in range(29, 50):
        r = struct.unpack('<28I', f.read(T + 0x70 * l, 0x70)); print('level', l, s(r[0]), 'story', r[12], 'free', r[13])
    for a in areas:
        f.write_u32(lt.NEXT_LEVEL, a); t0 = time.time()
        while time.time() - t0 < 60 and not (lt.area(f) == a and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
        time.sleep(3); ar = f.read_u32(lt.CUR_AREA); n = f.read_u32(ar + 0x1cc); p = f.read_u32(ar + 0x250)
        print('AREA', a, 'obstacles', n, 'Jango', vals(54), 'Jar Jar', vals(94), 'Yoda', vals(5))
        for i in range(8):
            c = f.read_u32(0x08804000 + 0x2498dc + 4 * i)
            if c: print('  player slot', i, 'number', struct.unpack('<h', f.read(c + 0xf22, 2))[0], 'behaves as', struct.unpack('<h', f.read(c + 0xf64, 2))[0])
        mask = f.read(0x08804000 + 0x2c12bc, 0x76); h = struct.unpack('<930h', f.read(f.read_u32(0x08804000 + 0x25d3a4), 1860)); need = {}
        for k in range(f.read_u32(S['ntab'])):
            e = struct.unpack('<I4h6B', f.read(S['tab'] + k * 20, 18))
            for x in e[1:5]:
                if x >= 0: need[x] = 1
        c = {x: f.read(0x08804000 + 0x31b2c0 + 0x40 * x, 0x40) for x in need}
        nm = lambda b: s(struct.unpack_from('<I', b)[0])
        print('  MASK', sum(bin(x).count('1') for x in mask), 'handles', sum(1 for x in h if x != -1))
        fi = lambda b: struct.unpack_from('<I', b, 4)[0] & 0x7fff
        on = lambda q: q < 930 and mask[q >> 3] >> (q & 7) & 1 and h[q] != -1
        print('  SAMPLES needed', len(need), 'silent', [(x, nm(b)) for x, b in sorted(c.items()) if not on(fi(b))])
        bd = f.read_u32(0x08804000 + 0x25c4a0); rt = f.read_u32(bd + 0x113c); print('  HAZE', struct.unpack('<2f4B', f.read(rt + 0x4604, 12)), 'drawn', struct.unpack('<6f', f.read(0x08804000 + 0x36ec88, 24)), 'par', f.read_u32(bd + 0x898))
finally: __import__('killmine').killmine()
