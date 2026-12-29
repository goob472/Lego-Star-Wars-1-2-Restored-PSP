"""sin, cos, tan, asin, atan2, hypot and products of vectors that come out the same to the last bit on every system.

+ - * / and the square root are exactly rounded everywhere; the C library's sin or pow, BLAS (numpy's @, dot) and einsum are
not, and the files made from them would differ between Windows, macOS and Linux. For the converters: x * x instead of x ** 2,
math.sqrt(x) instead of x ** .5. The series are those of FreeBSD's msun (as in atracdenc's detmath.c):
Copyright (C) 1993 by Sun Microsystems, Inc. All rights reserved. Permission to use, copy, modify, and distribute this software
is freely granted, provided that this notice is preserved."""
import math

_P1, _P1T = float.fromhex('0x1.921fb544p+0'), float.fromhex('0x1.0b4611a626331p-34')          # pi / 2 in two parts
_S = (-1.66666666666666324348e-01, 8.33333333332248946124e-03, -1.98412698298579493134e-04, 2.75573137070700676789e-06,
      -2.50507602534068634195e-08, 1.58969099521155010221e-10)
_C = (4.16666666666666019037e-02, -1.38888888888741095749e-03, 2.48015872894767294178e-05, -2.75573143513906633035e-07,
      2.08757232129817482790e-09, -1.13596475577881948265e-11)
_AT = (3.33333333333329318027e-01, -1.99999999998764832476e-01, 1.42857142725034663711e-01, -1.11111104054623557880e-01,
       9.09088713343650656196e-02, -7.69187620504482999495e-02, 6.66107313738753120669e-02, -5.83357013379057348645e-02,
       4.97687799461593236017e-02, -3.65315727442169155270e-02, 1.62858201153657823623e-02)
_AHI = (4.63647609000806093515e-01, 7.85398163397448278999e-01, 9.82793723247329054082e-01, 1.57079632679489655800e+00)
_ALO = (2.26987774529616870924e-17, 3.06161699786838301793e-17, 1.39033110312309984516e-17, 6.12323399573676603587e-17)


def _reduce(x):
    """x = n quarter turns + y + t, |y| <= pi / 4 -> n % 4, y, t"""
    if not abs(x) < 1e6: raise ValueError('an angle of %r' % x)
    n = round(x / 1.5707963267948966); a = x - n * _P1; b = n * _P1T; y = a - b
    return n & 3, y, (a - y) - b


def _ksin(x, y):
    z = x * x; r = _S[1] + z * (_S[2] + z * (_S[3] + z * (_S[4] + z * _S[5]))); v = z * x
    return x - ((z * (.5 * y - v * r) - y) - v * _S[0])


def _kcos(x, y):
    z = x * x; r = z * (_C[0] + z * (_C[1] + z * (_C[2] + z * (_C[3] + z * (_C[4] + z * _C[5]))))); h = .5 * z; w = 1.0 - h
    return w + (((1.0 - w) - h) + (z * r - x * y))


def sin(x):
    n, y, t = _reduce(float(x)); r = _kcos(y, t) if n & 1 else _ksin(y, t)
    return -r if n & 2 else r


def cos(x):
    n, y, t = _reduce(float(x)); r = _ksin(y, t) if n & 1 else _kcos(y, t)
    return -r if n in (1, 2) else r


def tan(x): return sin(x) / cos(x)


def atan(x):
    a = abs(x)
    if a < .4375: i = -1
    elif a < .6875: i, a = 0, (2.0 * a - 1.0) / (2.0 + a)
    elif a < 1.1875: i, a = 1, (a - 1.0) / (a + 1.0)
    elif a < 2.4375: i, a = 2, (a - 1.5) / (1.0 + 1.5 * a)
    else: i, a = 3, -1.0 / a
    z = a * a; s = 0.0
    for c in reversed(_AT): s = c + z * s
    r = a - a * (z * s) if i < 0 else _AHI[i] - ((a * (z * s) - _ALO[i]) - a)
    return -r if x < 0 else r


def atan2(y, x):
    y, x = float(y), float(x)
    if x == 0 or y == 0:
        if y == 0: return y if math.copysign(1.0, x) > 0 else math.copysign(math.pi, y)
        return math.copysign(math.pi / 2, y)
    r = atan(abs(y / x)) if abs(y) < 1e300 * abs(x) else math.pi / 2
    if x < 0: r = math.pi - (r - 1.2246467991473531772e-16)
    return -r if y < 0 else r


def asin(x): return atan2(x, math.sqrt((1.0 - x) * (1.0 + x)))


def hypot(x, y): return math.sqrt(x * x + y * y)


def radians(x): return x * (math.pi / 180)


def dot(a, b):
    """numpy's a @ b for a (..., n) and b (n) or (n, m), n small: the products added up from the left"""
    if b.ndim > 1: a = a[..., None]
    s = a[..., 0] * b[0] if b.ndim == 1 else a[..., 0, :] * b[0]
    for i in range(1, len(b)): s = s + (a[..., i] * b[i] if b.ndim == 1 else a[..., i, :] * b[i])
    return s
