"""The build scripts' slow inner loops in C (tools/fastlib/lswfast.c), through ctypes. `lib` is None when the library is not
there: the scripts then run their own Python versions, slower and with the same output. The depth lifts
(lsw_lift_*, lifts.py) have none: without it a scene needs the ones that were worked out beforehand.

Looked for at the path in LSW_FASTLIB (0 = do not use it: tests), else in tools/fastlib/build of the project."""
import ctypes, math, os, sys

ABI = 11
NAME = 'lswfast' + {'win32': '.dll', 'darwin': '.dylib'}.get(sys.platform, '.so')


error = None                  # why the library that is there cannot be used


def _load():
    global error
    p = os.environ.get('LSW_FASTLIB') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'fastlib', 'build', NAME)
    if p == '0' or not os.path.isfile(p): return None
    try:
        l = ctypes.CDLL(os.path.abspath(p)); l.lsw_abi.restype = ctypes.c_int64
        if l.lsw_abi() != ABI: raise OSError('version %d, not %d' % (l.lsw_abi(), ABI))
        _declare(l)
    except (OSError, AttributeError) as e:
        error = str(e); print('fastlib: %s not used (%s)' % (p, e), file=sys.stderr); return None
    return l


def _declare(l):
    P, I, D = ctypes.c_void_p, ctypes.c_int64, ctypes.c_double
    for name, res, args in (
            ('lsw_rnc2', I, (ctypes.c_char_p, I, P, I)), ('lsw_mesh', I, (P, P, P, P, P, I, P, P, P, I, P, P)), ('lsw_prints', None, (P, P, P, P, P, P, P, P, I, I, P)),
            ('lsw_lift_world', None, (P, I, P, P)), ('lsw_lift_scene', P, (P, P, I, P, I)), ('lsw_lift_free', None, (P,)),
            ('lsw_lift_pairs', I, (P, P, I, I, P, P, P, P, I, P, I)), ('lsw_lift_seen', None, (P, P, P, P, P, I, I)),
            ('lsw_lift_pictures', I, (P, I, P, P, P, P, P, P, P, P, P, I, D, P, P, I, D, P, P, I, I)),
            ('lsw_lift_share', None, (P, I, P, P, I, P, P, I, P)),
            ('lsw_lift_solve', D, (I, I, P, P, P, P, I, P, P, D, I, P)),
            ('lsw_h264_open', P, ()), ('lsw_h264_close', None, (P,)), ('lsw_h264_picture', I, (P, ctypes.c_char_p, I, I, I, I, I, I, P, I, P, P))):
        f = getattr(l, name); f.restype = res; f.argtypes = args


lib = _load()


def rnc2(src, usize):
    """-> the unpacked bytes, or None for the Python version to find out what is wrong"""
    out = ctypes.create_string_buffer(max(usize, 1))
    return ctypes.string_at(out, usize) if lib.lsw_rnc2(src, len(src), out, usize) == 0 else None


def mesh(strips, F, vsz, uv, orient, rgb1x, own_normals):
    """emit.encode_mesh's vertices, positions as they are (floats). -> (bytes, spheres), None: something is out of range"""
    import numpy as np
    V = [v for s in strips for v in s]; n = len(V)
    v = np.array([x[:5] for x in V], 'f8').reshape(-1, 5); c = np.array([x[5] for x in V], 'i4').reshape(-1, 4); lens = np.array([len(s) for s in strips], 'i4')
    if not (np.abs(v) < 3.4e38).all(): return None
    own = has = None
    if own_normals and 'n' in F and any(len(x) > 6 for x in V):
        has = np.array([len(x) > 6 for x in V], 'u1'); own = np.array([x[6] if len(x) > 6 else (0.0, 0.0, 0.0) for x in V], 'f8')
    f = []
    for k in ('uv', 'c', 'n', 'p'): f += [F[k][0], ord(F[k][1])] if k in F else [-1, 0]
    f = np.array([vsz] + f, 'i4'); uv = np.array(uv, 'f8'); o = np.array(list(orient[0]) + [orient[1]], 'f8') if orient else None
    out = np.zeros(n * vsz, 'u1'); sph = np.zeros((len(strips), 4)); at = lambda a: None if a is None else a.ctypes.data
    if lib.lsw_mesh(at(v), at(c), at(own), at(has), at(lens), len(lens), at(f), at(uv), at(o), rgb1x, at(out), at(sph)): return None
    return out.tobytes(), [[x[0], x[1], x[2], math.sqrt(x[3]) * 1.001 + 1e-5] for x in sph.tolist()]
