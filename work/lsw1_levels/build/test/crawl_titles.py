"""Issue #65: a chapter's crawl draws its title lines above the scrolling text, as LSW1 (0x26c4e8) and LSW2 (0x158e10) do:
the episode's name and title, "Chapter N" and the chapter's name. LSW1's levels are in no LSW2 episode list, so the drawer
skipped them; src/lsw1_flow.c (lsw1_crawl_title_ep / _rec) gives the drawer LSW1's episode and chapter.
Each case: new game -> the hub -> a breakpoint on the drawer, then the chapter's first area as the next area (the crawl
plays: the previous level is the hub; from the hub it lasts only as long as the load, so the breakpoint is armed first) ->
the four strings the drawer has at 0x159048 (s2 episode name, s3 title, s4 "Chapter N", s5 chapter name).
  LSW2 Secret Plans: Episode IV / A NEW HOPE / Chapter 1 / SECRET PLANS (unchanged);
  LSW1 chapters of each episode (e1_06: folder chapter_07, place 6): LSW1's episode texts (english 500/501, 530/531, 560/561), "Chapter <place in LSW1's
  episode list>" and the chapter's name;   LSW1's bonus level: LSW1's 571/572 ("Episode IV", "A NEW HOPE") and no
  chapter or name line (LSW1 0x26c508..0x26c530).
usage: python crawl_titles.py"""
import json, os, sys
import time as rt
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'LSW1-PSP', 'tools'))
import check_level_end as C, charnames
lt = C.lt; B = 0x08804000; NEXT = 0x25c420
man = json.load(open(os.path.join(ROOT, 'work', 'lsw1_levels', 'build', 'manifest.json')))
os.chdir(os.path.join(ROOT, 'LSW1-PSP')); T1 = charnames.lsw1_text('english'); os.chdir(HERE)
EP = {'e1': (1, 500), 'e2': (2, 530), 'e3': (3, 560)}
res = []


def lsw1_case(code, chapter):
    l = next(x for x in man['levels'] if x['code'] == code); ep = EP.get(code[:2])
    want = (T1[ep[1]], T1[ep[1] + 1], 'Chapter %d' % chapter, T1[l['lsw1_name_text']]) if ep else (T1[571], T1[572], None, None)
    return code, l['areas'][0], want


CASES = [('lsw2 secret plans', 1, ('Episode IV', 'A NEW HOPE', 'Chapter 1', 'SECRET PLANS')),
         lsw1_case('e1_01', 1), lsw1_case('e1_06', 6), lsw1_case('e2_03', 3), lsw1_case('e3_06', 6), lsw1_case('e4_01', 0)]


def titles(f, area):
    def cs(p):
        if not (0x08800000 <= p < 0x0c000000): return None
        b = f.read(p, 48).split(b'\0')[0]
        return b.decode('latin-1') if b and all(32 <= c < 127 for c in b) else None
    f.pausing = True; f.call('cpu.breakpoint.add', address=B + 0x159048, enabled=True); rt.sleep(0.3)
    f.write_u32(NEXT, area)                  # armed first: a small first area loads in a moment and its crawl is as short
    t0 = rt.time(); f.ws.settimeout(1); got = None
    while rt.time() - t0 < 90 and got is None:
        try: m = json.loads(f.ws.recv())
        except Exception: continue
        if m.get('event') != 'cpu.stepping': continue
        r = f.call('cpu.getAllRegs'); g = dict(zip(r['categories'][0]['registerNames'], r['categories'][0]['uintValues']))
        got = tuple(cs(g[k]) for k in ('s2', 's3', 's4', 's5'))
        f._send('cpu.resume', {})
    f.call('cpu.breakpoint.remove', address=B + 0x159048); f.ws.settimeout(10); f._send('cpu.resume', {}); f.pausing = False
    return got


for name, area, want in CASES:
    try:
        f = C.start(); f.wait_frames(120); got = titles(f, area)
        crawl = got is not None                  # the drawer ran: it runs only while the crawl is up (0x12ec9c)
        ok = crawl and got == want; res.append(ok)
        print('%-18s %s crawl %s got %s want %s' % (name, 'ok' if ok else 'WRONG', crawl, got, want), flush=True)
    except Exception as e:
        print(name, 'EXC', repr(e)[:200]); res.append(False)
    finally:
        __import__('killmine').killmine()
print('RESULT: %s (%d of %d)' % ('PASS' if res and all(res) else 'FAIL', sum(res), len(res)))
