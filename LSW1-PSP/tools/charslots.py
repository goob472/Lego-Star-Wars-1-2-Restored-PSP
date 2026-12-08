"""Give LSW1-only characters a slot in LSW2's static character table (BOOT.BIN .data 0x245414, 240 x 0x48 bytes:
+0 id, +8 folder*, +0xc name*, +0x14/+0x18 behaviour callbacks (= character class), ...).

The engine only loads characters listed there (chars\\<folder>\\<name>.txt looked up in charstxt.fpk), so every LSW1
character LSW2 lacks takes over the slot of an LSW2-only character of a compatible class: the slot's folder/name
pointers are redirected to new strings. The strings are written over long debug/error messages in .rodata (only
printed on failures). The pointer fields keep their R_MIPS_32 relocations, so new .rodata addresses are rebased.

usage: charslots.py [in BOOT.BIN] [out]   -> build/eboot_lsw1.bin + build/charslots.json
"""
import sys, os, re, json, struct, glob
sys.path.insert(0, os.path.dirname(__file__))
import fpk, charnames
BS = chr(92)
OFF = 0x74                      # file offset of vaddr 0 (segment 0)
TAB, N, ESZ = 0x245414, 240, 0x48
RO0, RO1 = 0x219170, 0x219170 + 0x219b0

H = (0x1856a0, 0x16cf4c); J = (0x185ce8, 0x186264); K = (0x1865f0, 0x176b08); V = (0x1778b4, 0x177c68)
G = (0x186aa8, 0x176c78); T = (0x1791f0, 0x179648); W = (0x1755dc, 0x1757e0); A = (0x175eac, 0x176030)
C = (0x178e24, 0x179098); D = (0x175244, 0x175478); P = (0, 0)
# LSW1-only character -> class preference (first class with a free donor wins)
WANT = {
    'bob': [J, H], 'darthsidious': [J, H],
    'captaintarpals': [H], 'clonearc': [H], 'gungan': [H], 'padmepilot': [H], 'padmeuptheduff': [H],
    'mawhonic': [H], 'zamwesell': [H], 'speederbiketrooper': [H], 'kamino': [H, K], 'lamasu': [H, K],
    'taunwe': [H, K], 'dexter': [K, H], 'spaceman': [H, P],
    'sebulba': [K, H], 'watto': [K, H], 'gasgano': [K, H], 'bossnass': [K, H], 'babyluke': [K, P],
    'babyleia': [K, P], 'medic': [D, K, P],
    'pitdroid': [D, K], 'kaminoandroid': [D, K], 'wa7': [D, K], 'buzzdroid': [D, P], 'battledroidcomp': [D, P],
    'droidstarfighter': [V], 'droidtrifighter': [V], 'jedistarfighter': [V], 'jedistarfighter_ep3': [V],
    'jedistarfighter_red_ep3': [V], 'naboostarfighter': [V], 'naboostarfighter_blue': [V],
    'naboostarfighter_lime': [V], 'vulturedroid': [V], 'republicgunship_green': [V], 'anakinsspeeder': [V, G],
    'zamsspeeder': [V, G], 'saucer': [V], 'gunganbongo': [V, G, T], 'speeder': [V, G], 'repteer': [V, G],
    'anakinspod': [G, T], 'anakinspod_green': [G, T], 'sebulbaspod': [G, T], 'gasganospod': [G, T],
    'miscpod': [G, T], 'miscpod2': [G, T], 'anothermiscpod': [G, T], 'anothermiscpod2': [G, T],
    'flashspeeder': [G, T], 'speeder_dooku': [G, T], 'stap': [G, T], 'wheelbike': [G, T],
    'republicatte': [A, W, T], 'aat': [W, T], 'att': [W, T], 'hailfiredroid': [W, T], 'dwarfspiderdroid': [W, T],
    'jumbohomingdroid': [W, T], 'mtt': [T, P],
    'kaadu': [C], 'boga': [C], 'falumpaset': [C],
    'tradefederationlandingship': [P], 'republiccruiser_undercarriage': [P], 'gunganball': [P, T],
}
# LSW2-only slots that should stay (hub/system objects) even though they are not LSW1 characters
KEEP = {'hanincarbonite', 'mini_super_star_destroyer', 'grabber', 'robot_base', 'magnet', 'grabbercontrol',
        'grabberr2control', 'curtains', 'skiffshadow'}


def cstr(B, a):
    e = B.index(b'\0', OFF + a); return B[OFF + a:e].decode('latin-1')


def table(B):
    out = []
    for k in range(N):
        w = struct.unpack_from('<18I', B, OFF + TAB + k * ESZ)
        out.append(dict(k=k, id=w[0], folder=cstr(B, w[2]), name=cstr(B, w[3]), cls=(w[5], w[6])))
    return out


def pool(B):
    """(addr, size) of long debug/error messages in .rodata, usable as string space."""
    ro = B[OFF + RO0:OFF + RO1]; out = []
    for m in re.finditer(rb'[\x20-\x7e\n]{40,}\x00', ro):
        if re.search(rb'(?i)error|warning|failed|can.t|cannot|too many|invalid|unable|overflow|alert', m.group()):
            out.append([RO0 + m.start(), len(m.group())])
    return out


def main(src, dst):
    B = bytearray(open(src, 'rb').read())
    rows = table(B)
    lsw1 = {os.path.basename(p)[:-4].lower() for p in glob.glob('work/lsw1/chars/*/*.ghg') + glob.glob('work/lsw1/chars/*/*.txt')}
    lsw1 |= {os.path.basename(p)[:-4].lower() for p in glob.glob('work/lsw1/chars/*.txt')}
    # LSW1-era minikits stay; LSW2-only minikits / characters are donors
    lsw1_minis = {'mini_republic_cruiser', 'mini_royal_starship', 'mini_sebulba_pod', 'mini_naboo_starfighter',
                  'mini_sith_infiltrator', 'mini_jedi_starfighter', 'mini_gunship', 'mini_dropship',
                  'mini_emergency_ship', 'mini_e3_jedi_starfighter', 'mini_wookie_cat', 'mini_e3_x_wing',
                  'mini_v_wing', 'mini_gungan_bongo', 'mini_solar_sailor', 'mini_atte'}
    donors = {}
    for r in rows:
        n = r['name'].lower()
        if n in lsw1 or n in lsw1_minis or n in KEEP or r['k'] == 127: continue
        donors.setdefault(r['cls'], []).append(r)
    for v in donors.values():          # prefer full characters over minikits as donors
        v.sort(key=lambda r: (r['name'].lower().startswith('mini_'), r['k']))
    # where each LSW1-only character's files live (folder, name) = its charstxt.fpk entry
    reg = {}
    for p in ['build/lsw1native/files/chars/charstxt.fpk', 'work/lsw2psp/chars/charstxt.fpk']:
        if os.path.exists(p):
            for f in fpk.read(open(p, 'rb').read())['files']:
                parts = f['name'].split(BS)
                reg.setdefault(parts[-1][:-4].lower(), (parts[1], parts[-1][:-4]))
    have = {r['name'].lower() for r in rows}
    assign = []; missing = []
    for ch, prefs in WANT.items():
        if ch in have: continue
        if ch not in reg: missing.append((ch, 'no registry entry')); continue
        for c in prefs:
            if donors.get(c):
                d = donors[c].pop(0); assign.append(dict(char=ch, folder=reg[ch][0], name=reg[ch][1], slot=d['k'],
                                                         donor=d['name'], cls='%x' % c[0])); break
        else:
            missing.append((ch, 'no free donor'))
    # write strings into the pool and repoint the slots
    P_ = pool(B); strs = {}

    def place(s):
        if s in strs: return strs[s]
        need = len(s) + 1
        for p in P_:
            if p[1] >= need:
                a = p[0]; B[OFF + a:OFF + a + need] = s.encode('latin-1') + b'\0'
                p[0] += need; p[1] -= need; strs[s] = a; return a
        raise RuntimeError('string pool full')
    for a in assign:
        o = OFF + TAB + a['slot'] * ESZ
        struct.pack_into('<II', B, o + 8, place(a['folder']), place(a['name']))
    text = charnames.apply(B, OFF, TAB, ESZ, assign, place)
    pairs = charnames.text_files(text)
    open('build/lsw1text/pairs.txt', 'w').write(''.join(p + chr(10) for p in pairs))
    open(dst, 'wb').write(B)
    json.dump(dict(assign=assign, missing=missing), open('build/charslots.json', 'w'), indent=1)
    print('slots assigned', len(assign), 'missing', missing, 'pool bytes used', sum(len(s) + 1 for s in strs))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'work/lsw2_psp_boot.bin',
         sys.argv[2] if len(sys.argv) > 2 else 'build/eboot_lsw1.bin')
