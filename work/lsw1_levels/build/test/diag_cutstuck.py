"""Pod area: let the lap time run out (no presses); dump the area's cut records (name, instance, +0x88 flags, +0x90 time)."""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open('work/inject/out_lsw1/blob_symbols.txt') if len(l.split()) == 2}
f = C.start(); aid = C.AREA[os.environ.get('POD_AREA', 'podrace_a')]['id']; f.write_u32(lt.NEXT_LEVEL, aid); lt.wait_area(f, aid, 150, presses_max=0)
t0 = time.time()
while time.time() - t0 < 120 and f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: time.sleep(0.5)
def cuts():
    area = f.read_u32(lt.CUR_AREA); n = f.read_u32(area + 0x10a8); out = []
    for i in range(n):
        r = area + 0x8a8 + i * 0x100
        nm = f.read(r + 8, 48).split(b'\0')[0].decode('latin1'); inst = f.read_u32(r + 4)
        fl = f.read_u32(inst + 0x88) if inst else 0; tm = struct.unpack('<f', f.read(inst + 0x90, 4))[0] if inst else 0
        sp = struct.unpack('<f', f.read(inst + 0x98, 4))[0] if inst else 0
        out.append((nm, hex(inst), hex(fl), round(tm, 2), round(sp, 2)))
    return out
print('cuts at start'); [print('  ', c) for c in cuts()]
t0 = time.time()
while time.time() - t0 < 60 and f.read(S['g_death_st'], 1)[0] != 1: time.sleep(0.25)
print('death_st', f.read(S['g_death_st'], 1)[0], 'failed', f.read(S['g_failed'], 1)[0], 'cut name', f.read(f.read_u32(S['g_death_cut']), 32).split(b'\0')[0])
for k in range(3):
    time.sleep(3); print('after %ds' % (3 * k + 3), 'fade', hex(f.read_u32(S['GAMEP_fade'])) if 'GAMEP_fade' in S else '', 'mstate', struct.unpack('<h', f.read(0x242d00, 2))[0])
    [print('  ', c) for c in cuts() if 'outoftime' in c[0] or 'podexplode' in c[0] or c[2] not in ('0x0',)]
__import__('killmine').killmine()
