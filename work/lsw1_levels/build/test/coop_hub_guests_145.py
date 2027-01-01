"""Issue #145 with two consoles (ad hoc, both clients launched by tools/harness/coop.py launch): the host has characters of both games
unlocked, the other player none. In the Cantina and in Dexter's Diner both consoles have the same people at the same places, those of
the host's save, each once.
usage: KEEP_EMU=1 coop.py launch GAME, coop_hub_guests_145.py OUT, coop.py kill. PASS/FAIL from memory"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..', '..', '..', '..')
SY = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
B, TWO, ONE = 0x08804000, (23, 97, 3, 5), (304, 242, 327, 318, 311, 320)            # LSW2: Luke, Gamorrean Guard, R2-D2, Yoda; LSW1: Qui-Gon, Emperor, Vader, Mace, R2-D2, Yoda
TWIN = {304: 99, 242: 1, 327: 35, 318: 57, 311: 3, 320: 5}


def unlock(f):
    b1 = bytearray(16)
    for i in ONE: b1[i - 242 >> 3] |= 1 << (i - 242 & 7)
    f.write(B + SY['lsw1_save_unl'], bytes(b1)); f.write(0x24a37c, struct.pack('<5h', *TWO, -1)); f.write_u32(0x25df18, 4)
    for o in (0x36ec00, 0x36ec20):
        for i in TWO: a = o + (i >> 5) * 4; f.write_u32(a, f.read_u32(a) | 1 << (i & 31))


src = open(os.path.join(HERE, "coop_checks.py"), encoding="utf-8").read().split("# ---- A: bounty table", 1)[0]
at = "lobby(p1); until("; assert src.count(at) == 1
exec(compile(src.replace(at, "unlock(p1)\n" + at), "coop_checks:join", "exec")); res = []


def check(name, good, **kw):
    res.append(bool(good)); log('%-66s %s %s' % (name, 'ok' if good else 'WRONG', kw if kw else ''))


def people(f):
    b = f.read_u32(0x25c558); raw = f.read(b, min(f.read_u32(0x25de9c), 64) * 0xf68); out = []
    for o in range(0, len(raw), 0xf68):
        if struct.unpack_from('<I', raw, o + 0x20c)[0] & 1: out.append((struct.unpack_from('<h', raw, o + 0xf22)[0], raw[o + 0x290] < 2) + tuple(round(x, 2) for x in struct.unpack_from('<3f', raw, o + 0x6c)))
    return out


CROWD = {0xa4, 0xc5, 0xa1}; STAFF = CROWD | {0x10, 0xb2, 10, 240, 241}; who = lambda i: TWIN.get(i, i)


def hub(name, secs, want):
    seen, same, twice = set(), 0, set(); t = time.time(); n = 0
    while time.time() - t < secs:
        both = []
        if not synced(lambda: both.extend(people(f) for f in ps), name): continue
        n += 1; same += both[0] == both[1]; ids = [who(p[0]) for p in both[0] if p[0] not in CROWD]; twice |= {i for i in ids if ids.count(i) > 1}
        seen |= {p[0] for p in both[0] if not p[1]}; time.sleep(3)
    check('%s: the same people at the same places on both consoles' % name, n >= 5 and same == n and healthy(), looks=n, same=same)
    check('%s: characters of both games from the host\'s save, each once' % name, len(seen & want) >= 4 and not twice and not seen - want - STAFF, seen=sorted(seen), twice=sorted(twice))


hub('Cantina', 75, set(TWIN.values()) | set(TWO))


p1.press('start'); time.sleep(2); k = p1.read_u32(B + SY['lsw1_pd_index'])
for _ in range(min(k, 9)): p1.press('down'); time.sleep(.5)
p1.press('cross')
there = until(lambda: all(area(f) == 59 and f.read_u32(NEXT) == 0xffffffff and f.player() for f in ps), 90, "the Diner on both"); time.sleep(5)
check("both in Dexter's Diner", there and healthy()); hub('Diner', 60, set(ONE) | {23, 97})
print('RESULT: %s (%d of %d checks)' % ('PASS' if R['connect'] and res and all(res) else 'FAIL', sum(res), len(res)), net(), flush=True)
