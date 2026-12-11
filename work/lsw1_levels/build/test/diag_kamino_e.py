"""diagnostic: Kamino_E boss ending - read the port's state (ke @blob), area record hooks and Jango's flags."""
import os, sys, time, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
aid = C.AREA['kamino_e']['id']
f.write_u32(lt.NEXT_LEVEL, aid)
print('reached', lt.wait_area(f, aid, 150, presses_max=0)); f.wait_frames(60)
KE = 0x3e6d3c
area = f.read_u32(lt.CUR_AREA); rec = f.read_u32(area + 0x12c)
print('record', hex(rec), [hex(f.read_u32(rec + o)) for o in (0x14, 0x18, 0x1c, 0x20, 0x24, 0x28)])
def jango():
    base = f.read_u32(C.CHARS); n = f.read_u32(C.NCHARS); out = []
    for k in range(min(n, 64)):
        c = base + k * C.CSTRIDE
        if (f.read_u32(c + 0xf20) >> 16) & 0xffff == 54:
            out.append(dict(k=k, c=hex(c), w208=hex(f.read_u32(c + 0x208)), w20c=hex(f.read_u32(c + 0x20c)),
                            b29b=f.read(c + 0x29b, 1)[0], bf35=f.read(c + 0xf35, 1)[0], dcc=hex(f.read_u32(c + 0xdcc))))
    return out
print('ke', f.read_u32(KE), hex(f.read_u32(KE + 4)), f.read(KE + 8, 1)[0])
print('jango', jango())
print(C.boss_beaten(f, 54))
for i in range(6):
    time.sleep(2)
    print('t', i, 'ke st', f.read(KE + 8, 1)[0], 'next', hex(f.read_u32(lt.NEXT_LEVEL)), 'area', lt.area(f), jango())
__import__('killmine').killmine()
