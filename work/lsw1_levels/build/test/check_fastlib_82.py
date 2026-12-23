"""Issue #82: the C library of the converters' slow loops (tools/fastlib/lswfast.c) gives the same bytes as their Python versions.

    python work/lsw1_levels/build/test/check_fastlib_82.py WORKDIR [scene ...]

WORKDIR: the work folder of a finished tools/full_build.py run (its extracted disc files). Without the emulator. Checked: made-up
meshes (also strips too short for a triangle), a character, and whole scenes (default: four, about a minute on a slow PC). Prints PASS / WRONG per check and RESULT."""
import glob, os, random, struct, sys, tempfile, time

work = os.path.abspath(sys.argv[1]); scenes = sys.argv[2:] or ['factory_a', 'kamino_intro1', 'gungan_e', 'maul_a']
P = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *['..'] * 4))
sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(P, 'tools'), os.path.join(P, 'LSW1-PSP', 'tools')]
import full_build                                        # noqa: E402  (makes the library when it is missing)
if not full_build.fastlib(): sys.exit('the library was not built')
os.chdir(os.path.join(work, 'root', 'LSW1-PSP'))
import emit, fastlib, ghg2phg                            # noqa: E402
import install_lsw1_levels as I                          # noqa: E402
LIB = fastlib.lib; bad = []


def both(f):
    """-> (what f gives with the library, without it), the times"""
    r = []; t = []
    for lib in (LIB, None):
        fastlib.lib = lib; t0 = time.time(); r.append(f()); t.append(time.time() - t0)
    fastlib.lib = LIB
    return r, t


def check(name, f):
    (a, b), t = both(f); ok = a == b and a is not None
    print('%s  %s (%.2f s, Python %.2f s)' % ('PASS ' if ok else 'WRONG', name, *t), flush=True)
    if not ok: bad.append(name)


def meshes():
    r = random.Random(82); f32 = lambda x: struct.unpack('<f', struct.pack('<f', x))[0]; out = []
    for _ in range(400):
        st = [[tuple(f32(r.randrange(-8, 8) / 8 + r.random() * 1e-3 * (r.random() < .2)) for _ in range(3)) + (f32(r.random() * 3), f32(r.random() * 3),
               tuple(r.randrange(256) for _ in range(4))) for _ in range(r.randint(1, 9))] for _ in range(r.randint(1, 6))]
        orient = ((0.1, 0.2, 0.3), r.choice((1, -1))) if r.random() < .5 else None
        out.append(repr(emit.encode_mesh(st, 0x1fe if r.random() < .5 else 0x1be, bytes(0x30), emit.as_is, orient)))
    return out


def scene(name):
    gsc = next(iter(glob.glob('work/lsw1/levels/*/*/*/%s.gsc' % name)), None)
    if not gsc: return None
    with tempfile.TemporaryDirectory() as d:
        o, st = I.gen_psc((gsc, os.path.join(d, name + '.psc')))
        if st.startswith('error'): return None
        with open(o, 'rb') as f: return f.read()


check('400 made-up meshes', meshes)
g = sorted(glob.glob('work/lsw1/chars/*/*.ghg'), key=os.path.getsize); g = g[len(g) // 2]
check('character ' + os.path.basename(g), lambda: ghg2phg.convert(open(g, 'rb').read(), os.path.basename(g)[:-4])[0])
for n in scenes: check('scene ' + n, lambda: scene(n))
print('RESULT: %s' % ('%d WRONG: %s' % (len(bad), ', '.join(bad)) if bad else 'all the same')); sys.exit(bool(bad))
