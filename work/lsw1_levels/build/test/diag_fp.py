import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
lt = C.lt
f = C.start()
aid = C.AREA[sys.argv[1] if len(sys.argv) > 1 else 'kashyyyk_d']['id']
f.write_u32(C.FREEPLAY, 1); f.write_u32(lt.NEXT_LEVEL, aid)
for i in range(12):
    time.sleep(3)
    try: st = f.call('cpu.status')
    except Exception as e: st = 'ERR %s' % e
    pcs = []
    try:
        for k in range(5):
            r = f.call('cpu.getReg', name='pc'); pcs.append(hex(r.get('uintValue', 0))); time.sleep(0.05)
    except Exception as e: pcs.append('ERR %s' % str(e)[:80])
    print(i, 'area', lt.area(f), st, pcs, flush=True)
__import__('killmine').killmine()
