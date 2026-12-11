import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt; S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work/inject/out_lsw1/blob_symbols.txt')) if len(l.split()) == 2}
play, status, fd = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]); f = C.start(); U = f.read_u32; I = lambda a: struct.unpack('<i', f.read(a, 4))[0]; h = lambda a: struct.unpack('<h', f.read(a, 2))[0]
def st(): return dict(area=lt.area(f), nxt=hex(U(lt.NEXT_LEVEL)), P=[(hex(p), h(p + 0xf22)) if 0x08800000 < p < 0x0c000000 else hex(p) for p in (U(0x2498dc), U(0x2498e0))], ctx=I(S['ctx_level']), last=(I(S['last_c1']), I(S['last_c2'])), ret=I(S['ret_level']), fp=U(0x25c330), sav=f.read(0x253b1c, 8).hex(), slots=[h(0x3707b0 + 2 * i) for i in range(3)])
def wait(a, s):
    t0 = time.time(); seen = None
    while time.time() - t0 < s:
        v = st()
        if v != seen: print('T %.1f' % (time.time() - t0), v, flush=True); seen = v
        if v['area'] == a and v['nxt'] == '0xffffffff' and time.time() - t0 > 2: return True
        time.sleep(.25)
if fd >= 0: f.write_u32(S['from_diner'], fd)
f.write_u32(lt.NEXT_LEVEL, play); wait(play, 110); time.sleep(5)
if status > 0: f.write_u32(lt.NEXT_LEVEL, status); wait(status, 60); time.sleep(3); print('T status', st(), flush=True)
f.write_u32(lt.NEXT_LEVEL, 0xb0); wait(59, 45); time.sleep(8); print('T end', st(), flush=True)
__import__('killmine').killmine()
