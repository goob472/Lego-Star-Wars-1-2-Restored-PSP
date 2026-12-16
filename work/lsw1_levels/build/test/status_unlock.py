"""The status screen's character unlock (page 5, #92): each new character's icon appears in the middle, then flies to its place
in the grid (LSW2 0x14b540 case 5: 0..0.5 appears, 2..3 flies to the slot 0xff92c finds in the grid list). A story win of an
LSW2 chapter (Blockade Runner) and of an LSW1 chapter (Negotiations) on a new save, then the status screen as the game builds
it. Checked: the unlock page is there, every character of it has a slot on the grid page shown, its step runs the whole flight
(seen flying, past 2.0, then the next step or page: the game ends a step at 3.0), and it is unlocked after. LSW1: it stays locked on the grid until its icon lands (lsw1_chars_new_landed, chars_lsw1.c),
its save bit (lsw1_save_unl) is set, and the LSW2 unlock bits (SAVE+0x380..0x3bf at 0x36ec00) are the same as before the win.
args: lsw2 | lsw1 (default both); env SHOTS=<dir> for window captures of the first flight (to look at, not pass / fail)."""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
import emuclock as time
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', os.environ.get('OUT', 'out_lsw1'), 'blob_symbols.txt')) if len(l.split()) == 2}
LIST = 0x24a48c                                   # grid record {list, cols, count}; list = 0x10-byte records, s16 id first
UNL = 0x2c0948                                    # unlock page's characters, -1 ends (0x148900 case 5 reads 0x2c0946 + 2 * step)
PAGES, NPAGES, CUR, STEP, T = 0x253b44, 0x253b29, 0x253b2a, 0x253b2b, 0x253ac4
NEW_IDS, NEW_LANDED = S['lsw1_chars_new_ids'], S['lsw1_chars_new_landed']
L1_UNL, L1_FIRST = S['lsw1_save_unl'], 242            # lsw1_save.c: bit (id - 242) of the LSW1 save's unlocked characters
L2_BITS = 0x36ec00                                # SAVE+0x380 / +0x3a0: LSW2's character bits, 64 bytes


def grid(f):
    l = f.read_u32(LIST); out = []
    for i in range(400):
        cid = struct.unpack('<h', f.read(l + 0x10 * i, 2))[0]
        if cid == -1: break
        out.append(cid)
    return out


def landed(f, cid):                               # LSW1 only: None if it is not one of this results screen's new characters
    for k in range(8):
        if struct.unpack('<h', f.read(NEW_IDS + 2 * k, 2))[0] == cid: return f.read(NEW_LANDED + k, 1)[0]
    return None


def go(f, area):
    f.write_u32(lt.NEXT_LEVEL, area); t0 = time.time()
    while time.time() - t0 < 90 and not (lt.area(f) == area and f.read_u32(lt.NEXT_LEVEL) == 0xffffffff): time.sleep(.4)
    f.wait_frames(60)


def run(game):
    f = C.start()
    try:
        if game == 'lsw2':
            go(f, 1); a1 = f.read_u32(f.read_u32(lt.CUR_AREA) + 0x12c); go(f, 2)
            a2 = f.read_u32(f.read_u32(lt.CUR_AREA) + 0x12c); st = a2 - a1
            status = [i for i in range(1, 30) if f.read_u32(a1 + st * (i - 1) + 4) & 0x40][0]
            go(f, 1)
        else:
            go(f, C.AREA['negotiations_a']['id']); status = C.AREA['negotiations_status']['id']
        l2_before = f.read(L2_BITS, 64)
        f.write_u32(0x25e0e8, 1)                  # the level was finished
        f.write_u32(lt.NEXT_LEVEL, status); t0 = time.time()
        while time.time() - t0 < 60 and not (lt.area(f) == status and f.read(NPAGES, 1)[0]): time.sleep(.1)
        n = f.read(NPAGES, 1)[0]; pages = list(f.read(PAGES, n)); g = grid(f); ids = []
        for k in range(8):
            v = struct.unpack('<h', f.read(UNL + 2 * k, 2))[0]
            if v == -1: break
            ids.append(v)
        page = struct.unpack('<i', f.read(S['lsw1_grid_page'], 4))[0]
        print(game, 'status area', status, 'pages', pages, 'grid page', page, 'unlock ids', ids, 'slots', [g.index(c) if c in g else -1 for c in ids], flush=True)
        ok = 5 in pages and bool(ids) and all(c in g for c in ids)
        fly = {}; ended = set(); last = 0; shots = os.environ.get('SHOTS'); shot_t = [1.4, 2.25, 2.5, 2.75, 2.95]; t0 = time.time()
        while ok and time.time() - t0 < 120:
            i = f.read(CUR, 1)[0]; cur = f.read(PAGES + i, 1)[0] if i < 24 else None
            if cur != 5:
                if fly: ended.add(last); break
                time.sleep(.05); continue
            step = f.read(STEP, 1)[0]; t = f.read_f32(T)
            if step != last: ended.add(last); last = step
            if 1 <= step <= len(ids):
                cid = ids[step - 1]; d = fly.setdefault(cid, {'slot': g.index(cid), 'tmax': 0, 'locked_in_flight': []})
                d['tmax'] = max(d['tmax'], t)
                if game == 'lsw1' and 2.0 < t < 2.8:      # mid-flight, and the same step still after the read (no race with its end)
                    v = landed(f, cid)
                    if f.read(STEP, 1)[0] == step and f.read_f32(T) >= t: d['locked_in_flight'].append(v == 0)
                if shots and step == 1 and shot_t and t >= shot_t[0]:
                    import wincap; wincap.grab(os.path.join(shots, '%s_t%.2f.png' % (game, t)), 0.5); shot_t.pop(0)
            time.sleep(.03)
        f.wait_frames(30)
        after = {c: (landed(f, c) and f.read(L1_UNL + ((c - L1_FIRST) >> 3), 1)[0] >> ((c - L1_FIRST) & 7) & 1 if game == 'lsw1'
                     else bool(f.read_u32(L2_BITS + 4 * (c >> 5)) >> (c & 31) & 1)) for c in ids}
        l2_same = game != 'lsw1' or f.read(L2_BITS, 64) == l2_before
        flew = ok and all(c in fly and fly[c]['tmax'] > 2.0 and k + 1 in ended for k, c in enumerate(ids))   # in flight, then the step ended (3.0)
        held = game != 'lsw1' or all(fly[c]['locked_in_flight'] and all(fly[c]['locked_in_flight']) for c in ids if c in fly)
        print(game, 'flight', {c: (d['slot'], round(d['tmax'], 2), all(d['locked_in_flight']) if d['locked_in_flight'] else '-') for c, d in fly.items()},
              'unlocked after', after, 'LSW2 bits unchanged', l2_same, flush=True)
        res = flew and held and all(after.values()) and l2_same
    except Exception as e:
        print(game, 'EXC', repr(e)[:300]); res = False
    finally:
        __import__('killmine').killmine()
    print(game, 'PASS' if res else 'FAIL', flush=True)
    return res


R = {g: run(g) for g in (sys.argv[1:] or ['lsw2', 'lsw1'])}
print('RESULT', 'PASS' if all(R.values()) else 'FAIL', R)
