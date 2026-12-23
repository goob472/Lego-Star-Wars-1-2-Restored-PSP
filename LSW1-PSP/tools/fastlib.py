"""The build scripts' slow inner loops in C (tools/fastlib/lswfast.c), through ctypes. `lib` is None when the library is not
there: the scripts then run their own Python versions, slower and with the same output.

Looked for at the path in LSW_FASTLIB (0 = do not use it: tests), else in tools/fastlib/build of the project."""
import ctypes, math, os, sys

ABI = 3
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
    # contact_view.seen's rays: along the normal, then six around it at each tilt
    rays = [(0, 0)] + [(t, i * math.pi / 3 + t) for t in (0.61, 1.13) for i in range(6)]
    l.lsw_trig((ctypes.c_double * 52)(*[g(x) for ray in rays for x in ray for g in (math.cos, math.sin)]))
    return l


def _declare(l):
    P, I, D = ctypes.c_void_p, ctypes.c_int64, ctypes.c_double
    for name, res, args in (
            ('lsw_reset', None, ()), ('lsw_rnc2', I, (ctypes.c_char_p, I, P, I)),
            ('lsw_plane_groups', I, (P, P, I, P, D, P)), ('lsw_shapes_overlap', I, (I, I, I)),
            ('lsw_depth_pairs', I, (P, P, P, P, P, I, D, D, I, P)), ('lsw_relations', None, (I, P, I, D, D, P)),
            ('lsw_any_front', I, (P, I, P, I, D, D)), ('lsw_tris', P, (P, P, P, I)), ('lsw_hit', None, (P, P, I, P, D, P)), ('lsw_clipped_overlap', I, (I, I, I, P, P)), ('lsw_hidden', I, (I, I, I, D, D, P, P)), ('lsw_points', I, (I, I, P)), ('lsw_first', None, (P, P, I, P, D, P, P)),
            ('lsw_table', P, (P, I)), ('lsw_close', I, (P, P, I, D, D, I, P)), ('lsw_seen', I, (I, I, P, P, P, D, D, D)),
            ('lsw_open_side', I, (I, I, I, P, D, D)), ('lsw_prints', None, (P, P, P, P, P, P, P, P, I, I, P)), ('lsw_mesh', I, (P, P, P, P, P, I, P, P, P, I, P, P))):
        f = getattr(l, name); f.restype = res; f.argtypes = args


lib = _load()
_flat = {}                    # id(strips) -> (strips, vertices, lengths): kept until reset()


def reset():
    """forget everything of the scene before (its face groups, triangle sets and tables must not be used any more)"""
    _flat.clear(); lib.lsw_reset()


def rnc2(src, usize):
    """-> the unpacked bytes, or None for the Python version to find out what is wrong"""
    out = ctypes.create_string_buffer(max(usize, 1))
    return ctypes.string_at(out, usize) if lib.lsw_rnc2(src, len(src), out, usize) == 0 else None


def _view(at, n, dtype='f8'):
    import numpy as np
    return np.frombuffer((ctypes.c_char * (n * np.dtype(dtype).itemsize)).from_address(at), dtype)


def _arr(a, dtype):
    import numpy as np
    return np.ascontiguousarray(a, dtype)


def plane_groups(strips, m, gap):
    """gen_disp.plane_groups; the triangles (e[6]) as an array, and e[7] = the group's address for the functions below"""
    import numpy as np
    f = _flat.get(id(strips))
    if f is None:
        f = (strips, np.array([v[:3] for s in strips for v in s], 'f8').reshape(-1, 3), np.array([len(s) for s in strips], 'i4'))
        if not np.isfinite(f[1]).all(): raise ValueError('a vertex that is not a number')
        _flat[id(strips)] = f
    m = np.array(m, 'f8'); out = ctypes.c_void_p()
    if not np.isfinite(m).all(): raise ValueError('a matrix that is not a number')
    n = lib.lsw_plane_groups(f[1].ctypes.data, f[2].ctypes.data, len(f[2]), m.ctypes.data, gap, ctypes.byref(out))
    if not n: return []
    a = _view(out.value, n * 14).reshape(n, 14); q = _view(out.value, n * 14, 'i8').reshape(n, 14)[:, 11:].tolist()
    T = _view(q[0][2], 9 * sum(x[1] for x in q)).reshape(-1, 3, 3); r = []; o = 0; at = out.value
    for x, (fs, nt, _t) in zip(a[:, :11].tolist(), q):
        r.append([(x[0], x[1], x[2]), x[3], x[4:7], x[7:10], x[10], fs, T[o:o + nt], at]); o += nt; at += 112
    return r


def addresses(groups):
    import numpy as np
    return np.array([e[7] for e in groups], 'i8')


def depth_pairs(L, gap, guard_gap, ok=None):
    """L: [(key, group)]. -> [(index, index)] of the pairs that pass every geometric test, in the order of the loops
    (ok: for the front guard, which groups may be the front one)"""
    import numpy as np
    n = len(L); g = addresses([e for _k, e in L]); out = ctypes.c_void_p()
    inst, part, pose = (np.array(x, 'i4') for x in ([k[0] for k, _e in L], [k[1] for k, _e in L], [len(k) for k, _e in L]))
    okb = np.array(ok, 'u1') if ok is not None else inst
    c = lib.lsw_depth_pairs(g.ctypes.data, inst.ctypes.data, part.ctypes.data, pose.ctypes.data, okb.ctypes.data, n, gap, guard_gap,
                            ok is not None, ctypes.byref(out))
    return _view(out.value, 2 * c, 'i4').reshape(-1, 2).tolist() if c else []


def relations(e, addr, gap, guard_gap):
    """moverank's relation of group e to many (their addresses()): 0 none, 1 on one plane, 2 closely in front"""
    import numpy as np
    out = np.zeros(len(addr), 'u1')
    lib.lsw_relations(e[7], addr.ctypes.data, len(addr), gap, guard_gap, out.ctypes.data)
    return out


def any_front(A, B, gap, guard_gap):
    """is a group of A closely in front of one of B? (both addresses())"""
    return bool(lib.lsw_any_front(A.ctypes.data, len(A), B.ctypes.data, len(B), gap, guard_gap))


def tris(T, lo, hi):
    T, lo, hi = (_arr(x, 'f8') for x in (T, lo, hi))
    return lib.lsw_tris(T.ctypes.data, lo.ctypes.data, hi.ctypes.data, len(T))


def hit(handle, P, dr, L):
    import numpy as np
    P = _arr(P, 'f8'); dr = _arr(dr, 'f8'); out = np.zeros(len(P), bool)
    lib.lsw_hit(handle, P.ctypes.data, len(P), dr.ctypes.data, L, out.ctypes.data)
    return out


def points(e, e2):
    """contact_view.points"""
    import numpy as np
    out = np.zeros((200, 3)); n = lib.lsw_points(e[7], e2[7], out.ctypes.data)
    return out[:n]


def first(handle, P, dr, L):
    """coverpatch.first with the triangles behind the handle (tris)"""
    import numpy as np
    P = _arr(P, 'f8'); dr = _arr(dr, 'f8'); i = np.zeros(len(P), 'i4'); t = np.zeros(len(P))
    lib.lsw_first(handle, P.ctypes.data, len(P), dr.ctypes.data, L, i.ctypes.data, t.ctypes.data)
    return list(zip(i.tolist(), t.tolist()))


def table(L):
    g = addresses([e for _k, e in L])
    return lib.lsw_table(g.ctypes.data, len(g))


def close(handle, G, reach, par, cover=False):
    """-> [(index in G, index in the table, off)]; cover: only those Planner.covers wants"""
    g = addresses(G); out = ctypes.c_void_p()
    n = lib.lsw_close(handle, g.ctypes.data, len(g), reach, par, cover, ctypes.byref(out))
    return _view(out.value, n, 'i4,i4,f8').tolist() if n else []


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
    return out.tobytes(), [[x[0], x[1], x[2], x[3] ** 0.5 * 1.001 + 1e-5] for x in sph.tolist()]
