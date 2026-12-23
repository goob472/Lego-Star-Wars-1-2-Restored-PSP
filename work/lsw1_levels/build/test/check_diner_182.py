"""Issue #182, Dexter's Diner: Yoda's hover chair and Jar Jar's double jump on the Diner's guests. PASS/FAIL from memory.

Cantina -> pause menu -> the Diner, with LSW1's Yoda and Jar Jar bought (lsw1_save_bought), so they are among the guests
(lsw1_crowd.c lsw1_crowd_load). Each is tagged with triangle the way a player takes over a guest.
1. A Yoda guest brings the Saucer's model (his hover chair, lsw1_moves.c lsw1_chair_needed): its model slot is set.
2. Tagged Yoda, sabre away, jumps: he hovers and the chair is drawn (lsw1_chair_drawn counts up).
3. Tagged Jar Jar (the LSW1 copy, L1jarjarbinks): jump, then jump again in the air: his double jump plays jump3
   (doublejump) and lands with land3 (doublejumpland), rising to about the jump2 apex as in LSW1 (0x279020); before the
   fix the copy did LSW2's generic lunge (action 0x1f, no animation of his). tools/post_baseid.py BRANCH_CONST.
  tools/venv-mac/bin/python work/lsw1_levels/build/test/check_diner_182.py
"""
import os, sys, struct
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools')); sys.path.insert(0, HERE)
import check_level_end as C
lt = C.lt
S = {l.split()[1]: int(l.split()[0], 16) for l in open(os.path.join(C.ROOT, 'work', 'inject', 'out_lsw1', 'blob_symbols.txt')) if len(l.split()) == 2}
G = lambda x: x + 0x08804000
res = []


def check(name, good, **kw):
    res.append(bool(good)); print('%-60s %s %s' % (name, 'ok' if good else 'WRONG', kw), flush=True)


try:
    f = C.start(); U = f.read_u32
    s16 = lambda a: struct.unpack('<h', f.read(a, 2))[0]
    fl3 = lambda a: struct.unpack('<3f', f.read(a, 12))
    sys_ = U(G(0x25bec8)); tab = U(sys_ + 0x20)
    names = {i: C.cstr(f, U(tab + i * 0x48 + 0xc), 24).lower() for i in range(U(sys_))}
    saucer = next(i for i in names if names[i] == 'saucer')
    yoda, jj = next(i for i in names if names[i] == 'l1yoda'), next(i for i in names if names[i] == 'l1jarjarbinks')
    for i in (yoda, jj):                                     # test assist: bought, so they come as guests
        a = S['lsw1_save_bought'] + ((i - 242) >> 3); f.write(a, bytes([f.read(a, 1)[0] | (1 << ((i - 242) & 7))]))
    for _ in range(5):
        f.press('start', 6); f.wait_frames(60)
        if f.menu_depth(): break
    for _ in range(min(U(S['lsw1_pd_index']), 9)): f.press('down'); f.wait_frames(15)
    f.press('cross')
    for k in range(900):
        if lt.area(f) == 59 and U(lt.NEXT_LEVEL) == 0xffffffff and f.player() > 0x08800000: break
        f.wait_frames(5)
    f.wait_frames(300)
    check('in the Diner', lt.area(f) == 59, area=lt.area(f))
    slot = lambda i: s16(U(sys_ + 0x1c) + 2 * i)
    base = U(G(0x25c558)); n = U(G(0x25de9c))
    guest = lambda t: next((base + i * 0xf68 for i in range(min(n, 64)) if U(base + i * 0xf68 + 0x20c) & 1 and s16(base + i * 0xf68 + 0xf22) == t), None)
    cy, cj = guest(yoda), guest(jj)
    check('Yoda and Jar Jar are guests', cy and cj, yoda=hex(cy or 0), jarjar=hex(cj or 0))
    check('1. the Saucer (his chair) is loaded with the Yoda guest', slot(saucer) >= 0, slot=slot(saucer))

    def take(c):
        for k in range(24):
            dx, dz = [(0.15, 0), (-0.15, 0), (0, 0.15), (0, -0.15)][k % 4]
            q = fl3(c + 0x6c); f.teleport(q[0] + dx, q[1] + 0.05, q[2] + dz, hold=0.1); f.wait_frames(4)
            f.press('triangle'); f.wait_frames(30)
            if U(G(0x2498dc)) == c: return True
        return False

    def jump(c, second=None):
        """actions (+0x4e) seen over 150 frames after a cross press (and a second one `second` frames later), height"""
        y0 = fl3(c + 0x6c)[1]; top = y0; seen = []
        f.press('cross', frames=6, wait=False)
        for fr in range(150):
            if fr == second: f.press('cross', frames=6, wait=False)
            a = s16(c + 0x4e)
            if not seen or seen[-1] != a: seen.append(a)
            top = max(top, fl3(c + 0x6c)[1]); f.wait_frames(1)
        f.wait_frames(90)
        return seen, round(top - y0, 2)

    check('Yoda tagged', cy and take(cy))
    if cy and U(G(0x2498dc)) == cy:
        if f.read(cy + 0xd69, 1)[0] == 1: f.press('cross', frames=6); f.wait_frames(90)     # the computer had him hovering (#200): land first
        f.stick(1, 0); f.wait_frames(30); f.stick(0, 0); f.wait_frames(60)
        d0 = U(S['lsw1_chair_drawn']); seen, h = jump(cy)
        check('2. Yoda hovers (hoverin 0x4a / hover 0xf) and the chair is drawn', 0x4a in seen and U(S['lsw1_chair_drawn']) - d0 > 10,
              acts=seen, drawn=U(S['lsw1_chair_drawn']) - d0)
    check('Jar Jar tagged', cj and take(cj))
    if cj and U(G(0x2498dc)) == cj:
        f.stick(1, 0); f.wait_frames(30); f.stick(0, 0); f.wait_frames(60)
        y0 = fl3(cj + 0x6c)[1]
        f.press('cross', frames=4); f.wait_frames(6); f.press('cross', frames=4, wait=False)
        seen, top = [], y0
        for _ in range(150):
            a = s16(cj + 0x4e)
            if not seen or seen[-1] != a: seen.append(a)
            top = max(top, fl3(cj + 0x6c)[1]); f.wait_frames(1)
        print('  double jump actions', seen, 'height', round(top - y0, 2), flush=True)
        check('3. Jar Jar double jumps: jump3 (his doublejump), then land3', 14 in seen and 21 in seen and 0x1f not in seen, acts=seen)
        # the samples start only once the second press has gone out (he is past his peak then): above the single jump's apex
        check('3. ... rising above his single jump\'s apex (0.41)', top - y0 > 0.5, height=round(top - y0, 2))
    print('PASS' if all(res) else 'FAIL', '%d of %d' % (sum(res), len(res)))
finally:
    __import__('killmine').killmine()
