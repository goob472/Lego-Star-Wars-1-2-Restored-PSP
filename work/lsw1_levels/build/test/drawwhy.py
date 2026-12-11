import os, sys, glob, collections
sys.path.insert(0, 'LSW1-PSP/tools')
import gen_disp, geom
cap = {}
def grab(name, objs, insts, mats, parts, obj_parts, norm, specs): cap.update(locals()); raise StopIteration
gen_disp._gen_core = grab
for n in sys.argv[1:]:
    p = [x for x in glob.glob('LSW1-PSP/work/lsw1/levels/**/%s.gsc' % n, recursive=True)][0]
    try: gen_disp.gen(open(p, 'rb').read(), name=os.path.basename(p), src_path=p)
    except StopIteration: pass
    import struct
    b = open(p, 'rb').read(); c = {t: (q, s) for t, q, s in gen_disp.chunks(b)[0]}; q, s = c['OBJ0']; raw = geom.ps2_objects(b[q:q + s], q)
    O, I, OP, PT, M = cap['objs'], cap['insts'], cap['obj_parts'], cap['parts'], cap['mats']; cnt = collections.Counter(i['obj'] for i in I)
    rows = []
    for k in range(len(O)):
        L = [x for x in OP[k] if PT[x]['strips']]; t = sum(sum(max(0, len(s) - 2) for s in PT[x]['strips']) for x in L); v = sum(sum(len(s) for s in PT[x]['strips']) for x in L)
        src = len(raw[k]['parts']) if k < len(raw) else -1
        rows.append((cnt[k] * len(L), k, cnt[k], len(L), src, t, v, sum(len(PT[x]['strips']) for x in L), len({PT[x]['mat'] for x in L})))
    rows.sort(reverse=True); tot = sum(r[0] for r in rows); src = sum(r[2] * max(0, r[4]) for r in rows)
    print('##', n, 'draws now', tot, '| draws in the PS2 file', src, '| tris', sum(r[2] * r[5] for r in rows), 'verts', sum(r[2] * r[6] for r in rows), 'strips', sum(r[2] * r[7] for r in rows), '| materials', len(M), '(clones)', len(M) - struct.unpack_from('<I', b, c['MS00'][0] + 8)[0])
    for r in rows[:9]: print('   draws %5d  obj %4d  inst %3d  parts %4d (PS2 %3d)  tris %6d  verts %6d  strips %5d  materials %3d' % r)
