"""Reproduce the owner's crash of 2026-12-11: end of Negotiations (LSW1 level 1) -> status screen -> save -> Dexter's Diner.
New game -> warp into Negotiations_C -> the closing cut area (as its door does) -> the status area -> press through the pages and the save, pick the Diner.
On macOS the headless PPSSPP runs with --strict-mem: a bad memory access stops the CPU, and this prints pc / ra / stack.
usage: python work/lsw1_levels/build/test/crash_neg_diner.py [CHOICE=diner|continue]"""
import os, sys, time, struct
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
import check_level_end as C
C.LEVEL_OF_NEG = next(l['id'] for l in C.man['levels'] if l['code'] == 'e1_01')
lt = C.lt; B = 0x08804000
LAST, OUTRO, STATUS = C.AREA['negotiations_c']['id'], C.AREA['failedneg_outro']['id'], C.AREA['negotiations_status']['id']


def st(f):
    return dict(area=lt.area(f), nl=hex(f.read_u32(lt.NEXT_LEVEL)), pick=f.read(0x253b2e, 1)[0])


def regs(f):
    r = f.call('cpu.getAllRegs')['categories'][0]; R = dict(zip(r['registerNames'], r['uintValues']))
    print('REGS', {k: hex(v) + (' (%#x)' % (v - B) if B <= v < B + 0x500000 else '') for k, v in R.items()
                   if k in ('pc', 'ra', 'a0', 'a1', 'a2', 'a3', 'v0', 'v1', 's0', 's1', 's2', 's3', 'sp', 't9')}, flush=True)
    w = struct.unpack('<64I', f.read(R['sp'], 256)); print('STACK code', [hex(x - B) for x in w if B + 0x1000 < x < B + 0x500000], flush=True)


import shutil, fast
if fast.MAC: shutil.rmtree(os.path.join(fast.MAC_MS, '45011', 'PSP', 'SAVEDATA'), ignore_errors=True)   # the route expects a first save
f = C.start()
print('hub', st(f), flush=True)
if os.environ.get('WATCH_HEAD'):   # log (no break) every write of the engine's draw-list head 0x23b8c0+0x510 (needs PPSSPP_CPU=ir and PPSSPP_LOG=1)
    f.call('memory.breakpoint.add', address=B + 0x23bdd0, size=4, enabled=False, log=True, read=False, write=True, change=False,
           logFormat='HEAD removed {t0} new head {a1} ra {ra}')
    if os.environ.get('WATCH_NODE'):
        f.call('memory.breakpoint.add', address=int(os.environ['WATCH_NODE'], 16), size=0x24, enabled=False, log=True, read=False,
               write=True, change=False, logFormat='NODE write pc {pc} ra {ra}')
try:
    S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
    f.write_u32(S['from_diner'], C.LEVEL_OF_NEG)      # entered from the Diner's door, as the owner did
    f.write_u32(lt.NEXT_LEVEL, LAST); print('Negotiations_C loaded', lt.wait_area(f, LAST, 150, presses_max=0), st(f), flush=True)
    f.wait_frames(120)
    f.write_u32(lt.NEXT_LEVEL, OUTRO)              # as door_mtt1 does: the closing cut, whose end loads the status area
    for k in range(60):
        f.wait_frames(120); s = st(f)
        if s['area'] == STATUS and s['nl'] == '0xffffffff': break
        if s['area'] == OUTRO and k >= 2: f.press('start')    # skip the cut
    print('status area loaded', st(f), flush=True)
    lt.shot(f, 'neg_status_0')
    # pages -> menu (0 Continue Story, 1 Dexter's Diner; cursor 0x25d768) -> the choice -> PSP save dialog -> next area
    want = 1 if os.environ.get('CHOICE', 'diner') == 'diner' else 0
    chosen = False
    for k in range(40):
        if lt.area(f) != STATUS or f.read_u32(lt.NEXT_LEVEL) != 0xffffffff: break
        if not chosen and want == 1 and f.read_u32(0x25d768) != 1: f.press('down'); f.wait_frames(20)
        if not chosen and f.read_u32(0x25d768) == want and want == 1: chosen = True; print('cursor on the Diner', flush=True)
        saved = os.path.isdir(os.path.join(f.memstick, 'PSP', 'SAVEDATA')) and os.listdir(os.path.join(f.memstick, 'PSP', 'SAVEDATA'))
        f.wait_frames(150); f.press(('circle', 'start', 'cross')[k % 3] if saved else 'cross'); f.wait_frames(60)   # after the save: ○ closes the dialog
        print('step', k, 'cursor', f.read_u32(0x25d768), 'saves', len(os.listdir(os.path.join(f.memstick, 'PSP', 'SAVEDATA'))) if os.path.isdir(os.path.join(f.memstick, 'PSP', 'SAVEDATA')) else 0, st(f), flush=True)
        if os.environ.get('STOP_AT_MENU') and chosen: print('STOPPED AT MENU', flush=True); raise SystemExit
    for k in range(90):
        f.wait_frames(60); s = st(f); print(k, s, flush=True)
        if s['nl'] == '0xffffffff' and s['area'] not in (STATUS, 0xffffffff, -1):
            print('SKIPPED', f.read_u32(S['l1dw_skipped']), flush=True); print('REACHED', 'DINER' if s['area'] == lt.DINER else 'AREA %d' % s['area'], flush=True); f.wait_frames(600); print('still alive', st(f), flush=True); lt.shot(f, 'neg_after'); break
    print('RESULT: no crash', flush=True)
except Exception as e:
    print('EXC', str(e)[:400], flush=True)
    try: regs(f)
    except Exception as e2: print('regs err', str(e2)[:150])
    print('RESULT: CRASH', flush=True)
if not os.environ.get('KEEP_EMU'): __import__('killmine').killmine()
