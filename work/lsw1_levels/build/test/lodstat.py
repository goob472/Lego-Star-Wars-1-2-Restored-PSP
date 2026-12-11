"""Per LSW1 scene: triangles drawn (all instances, no culling) always-max-detail (now) vs LSW1's own distance LOD, averaged over camera spots; plus batch statistics."""
import os, sys, glob, random, json
R = 'LSW1-PSP/tools'; sys.path.insert(0, R); os.environ['GEN_LOD'] = '1'
import gen_disp, geom
cap = {}
def grab(name, objs, insts, mats, parts, obj_parts, norm, specs): cap.update(locals()); raise StopIteration
gen_disp._gen_core = grab
out = {}; random.seed(1)
for p in sorted(glob.glob('LSW1-PSP/work/lsw1/levels/**/*.gsc', recursive=True)):
    n = os.path.basename(p)[:-4].lower()
    if any(w in n for w in ('status', 'intro', 'outro', 'jim')) or os.sep + 'jim' + os.sep in p: continue
    try: gen_disp.gen(open(p, 'rb').read(), name=os.path.basename(p), src_path=p)
    except StopIteration: pass
    except Exception as e: print(n, 'ERR', type(e).__name__, str(e)[:80]); continue
    O, I, OP, PT = cap['objs'], cap['insts'], cap['obj_parts'], cap['parts']
    tri = [sum(sum(max(0, len(s) - 2) for s in PT[q]['strips']) for q in OP[k]) for k in range(len(O))]; npt = [sum(1 for q in OP[k] if PT[q]['strips']) for k in range(len(O))]
    spec = {s['tail'][0] for s in cap['specs']}; L = []
    for li, ins in enumerate(I):
        if ins['obj'] >= len(O): continue
        ch = geom.lod_chain(O, ins['obj']); m = ins.get('m') or ins.get('mat') or ins.get('mtx'); L.append((li, ins, ch, m))
    if not L or L[0][3] is None: print(n, 'keys', sorted(I[0].keys())); break
    pos = [tuple(m[12:15]) if len(m) == 16 else tuple(m[3][:3]) for _, _, _, m in L]
    now = lod = safe = 0; dn = dl = 0; cams = random.sample(pos, min(12, len(pos)))
    for c in cams:
        for (li, ins, ch, m), q in zip(L, pos):
            d2 = sum((a - b) ** 2 for a, b in zip(c, q))
            if d2 > 60 * 60: continue
            if not ch: t = tri[ins['obj']]; k = npt[ins['obj']]; now += t; lod += t; safe += t; dn += k; dl += k; continue
            best = max((k for k, _ in ch), key=lambda k: tri[k]); e = 0
            while e < len(ch) - 1 and d2 < ch[e][1]: e += 1
            now += tri[best]; lod += tri[ch[e][0]]; dn += npt[best]; dl += npt[ch[e][0]]
            safe += tri[best] if (ins['flags'] & 0x20 or li in spec or ins.get('anim')) else tri[ch[e][0]]
    z = len(cams); out[n] = dict(inst=len(L), chains=sum(1 for x in L if x[2]), tri_now=now // z, tri_lod=lod // z, tri_lod_static=safe // z, draws_now=dn // z, draws_lod=dl // z)
    print('%-18s inst %5d chains %5d | tris %7d -> %7d (%3d%%, static only %3d%%) | draws %5d -> %5d' % (n, len(L), out[n]['chains'], now // z, lod // z, 100 * lod // max(1, now), 100 * safe // max(1, now), dn // z, dl // z), flush=True)
json.dump(out, open('work/lsw1_levels/build/logs/lodstat.json', 'w'))
