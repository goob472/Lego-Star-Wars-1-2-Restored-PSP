/* lswfast: the slow inner loops of the build scripts in C, called through LSW1-PSP/tools/fastlib.py (ctypes).
 *
 * Each function does the arithmetic of the Python code it stands in for, in doubles and in the same order, so the files that
 * are built stay the same to the last byte. Compile without contraction (-ffp-contract=off): a fused multiply-add rounds
 * differently. Without this library the scripts run their Python versions (slower, same output).
 * The depth lifts (lsw_lift_*, lifts.py) are here only: there is no Python version of them.
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

#define ABI 11
API int64_t lsw_abi(void) { return ABI; }

static void* xmalloc(size_t n) { void* p = malloc(n ? n : 1); if (!p) abort(); return p; }

/* ---------------------------------------------------------------- RNC ProPack method 2 (rnc.py) */
static uint16_t crc_tab[8][256];

static uint16_t crc16(const uint8_t* b, size_t n)
{
	uint32_t c = 0;
	if (!crc_tab[0][1]) {
		int i, k;
		for (i = 0; i < 256; i++) {
			uint32_t x = i;
			for (k = 0; k < 8; k++) x = x & 1 ? (x >> 1) ^ 0xA001 : x >> 1;
			crc_tab[0][i] = x;
		}
		for (k = 1; k < 8; k++)
			for (i = 0; i < 256; i++) crc_tab[k][i] = (crc_tab[k - 1][i] >> 8) ^ crc_tab[0][crc_tab[k - 1][i] & 255];
	}
	for (; n >= 8; n -= 8, b += 8)
		c = crc_tab[7][(b[0] ^ c) & 255] ^ crc_tab[6][b[1] ^ (c >> 8)] ^ crc_tab[5][b[2]] ^ crc_tab[4][b[3]] ^
		    crc_tab[3][b[4]] ^ crc_tab[2][b[5]] ^ crc_tab[1][b[6]] ^ crc_tab[0][b[7]];
	while (n--) c = (c >> 8) ^ crc_tab[0][(c ^ *b++) & 255];
	return (uint16_t)c;
}

/* 0: done; 1: damaged data; 2: wrong checksum. out: the unpacked size that stands in the header */
API int64_t lsw_rnc2(const uint8_t* src, int64_t n, uint8_t* out, int64_t usize)
{
	const uint8_t *p = src + 18, *end = src + n;
	uint8_t *o = out, *oend = out + usize;
	unsigned bb = 0; int bc = 0;
	if (n < 18) return 1;
#define BYTE() (p < end ? *p++ : (bad = 1, 0))
#define BIT() (bc ? 0 : (bb = BYTE(), bc = 8), (bb >> --bc) & 1)
	int bad = 0;
	(void)BIT(); (void)BIT();
	while (o < oend && !bad) {
		int64_t len, off;
		if (!BIT()) { *o++ = BYTE(); continue; }
		if (BIT()) {
			if (BIT()) {
				if (BIT()) {
					len = BYTE() + 8;
					if (len == 8) { (void)BIT(); continue; }
				} else len = 3;
			} else { len = 2; off = BYTE() + 1; goto copy; }
		} else {
			len = BIT() + 4;
			if (BIT()) len = ((len - 1) << 1) + BIT();
			if (len == 9) {
				len = BIT(); len = len << 1 | BIT(); len = len << 1 | BIT(); len = len << 1 | BIT();
				len = (len << 2) + 12;
				if (len > end - p) return 1;
				if (len > oend - o) len = oend - o;      /* the end is cut off, as in Python */
				memcpy(o, p, len); o += len; p += len;
				continue;
			}
		}
		off = 0;
		if (BIT()) {
			off = BIT();
			if (BIT()) {
				off = (off << 1 | BIT()) | 4;
				if (!BIT()) off = off << 1 | BIT();
			} else if (!off) off = BIT() + 2;
		}
		off = (off << 8 | BYTE()) + 1;
copy:
		if (off > o - out) return 1;
		if (len > oend - o) len = oend - o;
		while (len--) { *o = o[-off]; o++; }
	}
	if (bad) return 1;
	return crc16(out, usize) == (src[12] << 8 | src[13]) ? 0 : 2;
}

/* ---------------------------------------------------------------- numbers as Python makes them */
struct dd { double hi, lo; };

static struct dd two_prod(double a, double b)            /* a * b exactly (Dekker) */
{
	const double S = 134217729.0;
	double t = S * a, ah = t - (t - a), al = a - ah, bh, bl;
	struct dd r;
	t = S * b; bh = t - (t - b); bl = b - bh;
	r.hi = a * b;
	r.lo = ((ah * bh - r.hi) + ah * bl + al * bh) + al * bl;
	return r;
}

/* round(x, k) * 10**k for scale = 10**k: Python rounds the exact value, a tie to the even digit */
static int64_t dec_round(double x, double scale)
{
	struct dd p = two_prod(x, scale);
	double r = rint(p.hi), f = p.hi - r;
	if (f == 0.5 && p.lo > 0) r += 1;
	else if (f == -0.5 && p.lo < 0) r -= 1;
	return (int64_t)r;
}

API int64_t lsw_dec_round(double x, double s) { return dec_round(x, s); }

/* ---------------------------------------------------------------- a table of 4-number keys, in the order they come */
struct keys { int64_t (*k)[4]; int32_t* slot; int32_t n; uint32_t mask; };

static void keys_init(struct keys* t, int32_t most)
{
	uint32_t c = 16;
	while (c < (uint32_t)most * 2) c *= 2;
	t->k = xmalloc(sizeof(*t->k) * (most ? most : 1)); t->slot = xmalloc(sizeof(int32_t) * c);
	memset(t->slot, 0xff, sizeof(int32_t) * c); t->n = 0; t->mask = c - 1;
}

static void keys_free(struct keys* t) { free(t->k); free(t->slot); }

static int32_t keys_find(struct keys* t, const int64_t k[4], int add)
{
	uint64_t h = 1469598103934665603ULL; int i; uint32_t s;
	for (i = 0; i < 4; i++) { h ^= (uint64_t)k[i]; h *= 1099511628211ULL; h ^= h >> 29; }
	for (s = (uint32_t)h & t->mask; t->slot[s] >= 0; s = (s + 1) & t->mask)
		if (!memcmp(t->k[t->slot[s]], k, sizeof(int64_t) * 4)) return t->slot[s];
	if (!add) return -1;
	memcpy(t->k[t->n], k, sizeof(int64_t) * 4);
	t->slot[s] = t->n;
	return t->n++;
}

static double dot(const double* a, const double* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

static void norm3(double* a) { const double l = sqrt(dot(a, a)); a[0] /= l; a[1] /= l; a[2] /= l; }
static void cross3(const double* a, const double* b, double* r)
{
	r[0] = a[1] * b[2] - a[2] * b[1]; r[1] = a[2] * b[0] - a[0] * b[2]; r[2] = a[0] * b[1] - a[1] * b[0];
}

/* ---------------------------------------------------------------- vertices (emit.encode_mesh, positions as they are) */
/* Python's sum() of three numbers (compensated since 3.12) */
static double py_sum3(double a, double b, double c)
{
	double s = a, r = 0, t;
	t = s + b; r += fabs(s) >= fabs(b) ? (s - t) + b : (b - t) + s; s = t;
	t = s + c; r += fabs(s) >= fabs(c) ? (s - t) + c : (c - t) + s; s = t;
	return r && isfinite(r) ? s + r : s;
}

struct mesh_fmt { int32_t size, uv, uvf, c, cf, n, nf, p, pf; };        /* a vertex' size; offset (-1: none) and format of its fields */

static void put_f(uint8_t* o, double x) { const float f = (float)x; memcpy(o, &f, 4); }
static void put_h(uint8_t* o, int v) { o[0] = v & 255; o[1] = v >> 8 & 255; }

/* The vertices of a mesh, with emit._normals' normals (per place the sum of its triangles' normals) where the data have none.
 * v: x y z u v per vertex, col: r g b a, own: the data's normals or NULL (has[i]: this vertex has one), len: the strips' lengths.
 * out: the vertices; sph: per strip centre and largest squared distance from it. 0: done, 1: a number out of range */
API int64_t lsw_mesh(const double (*v)[5], const int32_t (*col)[4], const double (*own)[3], const uint8_t* has, const int32_t* len, int64_t ns,
                     const struct mesh_fmt* F, const double* uv, const double* orient, int64_t rgb1x, uint8_t* out, double (*sph)[4])
{
	int64_t nv = 0, s, i, k, bad = 0; struct keys keys; double (*acc)[3] = NULL; int32_t* at = NULL; uint8_t* used = NULL; int a;
	for (s = 0; s < ns; s++) nv += len[s];
	if (F->n >= 0) {
		int64_t b = 0;
		keys_init(&keys, (int32_t)nv); acc = calloc(nv + 1, sizeof(*acc)); at = xmalloc(sizeof(*at) * nv); used = calloc(nv + 1, 1);
		if (!acc || !used) abort();
		/* places in the order the triangles name them do not matter: only the sums do */
		for (i = 0; i < nv; i++) {
			const int64_t q[4] = { dec_round(v[i][0], 1e4), dec_round(v[i][1], 1e4), dec_round(v[i][2], 1e4), 0 };
			at[i] = keys_find(&keys, q, 1);
		}
		for (s = 0; s < ns; b += len[s], s++)
			for (k = 2; k < len[s]; k++) {
				const int64_t A = b + (k % 2 == 0 ? k - 2 : k - 1), B = b + (k % 2 == 0 ? k - 1 : k - 2), C = b + k;
				const double ux = v[B][0] - v[A][0], uy = v[B][1] - v[A][1], uz = v[B][2] - v[A][2];
				const double vx = v[C][0] - v[A][0], vy = v[C][1] - v[A][1], vz = v[C][2] - v[A][2];
				const double n[3] = { uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx };
				used[at[A]] = used[at[B]] = used[at[C]] = 1;
				for (a = 0; a < 3; a++) { acc[at[A]][a] += n[a]; acc[at[B]][a] += n[a]; acc[at[C]][a] += n[a]; }
			}
	}
	for (i = 0; i < nv; i++) {
		uint8_t* o = out + i * F->size;
		if (F->uv >= 0) {
			if (F->uvf == 'h') {
				const double x = rint((v[i][3] - uv[0]) / uv[1] * 32767), y = rint((v[i][4] - uv[2]) / uv[3] * 32767);
				if (!(fabs(x) < 32768 && fabs(y) < 32768)) bad = 1; else { put_h(o + F->uv, (int)x); put_h(o + F->uv + 2, (int)y); }
			} else { put_f(o + F->uv, v[i][3]); put_f(o + F->uv + 4, v[i][4]); }
		}
		if (F->c >= 0) {
			int c[4];
			for (a = 0; a < 4; a++) c[a] = col[i][a];
			if (F->cf == 'H') {
				if (rgb1x) for (a = 0; a < 3; a++) c[a] >>= 1;
				for (a = 0; a < 4; a++) c[a] = c[a] * 2 < 255 ? c[a] * 2 : 255;
				put_h(o + F->c, (c[0] >> 3) | (c[1] >> 3) << 5 | (c[2] >> 3) << 10 | (c[3] >= 128) << 15);
			} else {
				for (a = 0; a < 4; a++) { const int d = rgb1x && a < 3 ? c[a] : c[a] * 2; o[F->c + a] = (uint8_t)(d < 255 ? d : 255); }
			}
			for (a = 0; a < 4; a++) if (col[i][a] < 0) bad = 1;
		}
		if (F->n >= 0) {
			double n[3];
			if (own && has[i]) memcpy(n, own[i], sizeof(n));
			else {
				static const double up[3] = { 0, 1, 0 };                       /* a place in no triangle */
				const double* t = used[at[i]] ? acc[at[i]] : up; double l = sqrt(py_sum3(t[0] * t[0], t[1] * t[1], t[2] * t[2]));
				if (l == 0) l = 1;
				for (a = 0; a < 3; a++) n[a] = 1.0 * t[a] / l;
				if (orient && py_sum3(n[0] * (v[i][0] - orient[0]), n[1] * (v[i][1] - orient[1]), n[2] * (v[i][2] - orient[2])) * orient[3] < 0)
					for (a = 0; a < 3; a++) n[a] = -n[a];
			}
			for (a = 0; a < 3; a++) {
				if (F->nf == 'b') { const double q = trunc(n[a] * 127); o[F->n + a] = (uint8_t)(int8_t)(q > 127 ? 127 : q < -127 ? -127 : q); }
				else if (F->nf == 'h') { const double q = trunc(n[a] * 32767); put_h(o + F->n + 2 * a, (int)(q > 32767 ? 32767 : q < -32768 ? -32768 : q)); }
				else put_f(o + F->n + 4 * a, n[a]);
				if (n[a] != n[a]) bad = 1;
			}
		}
		for (a = 0; a < 3; a++) put_f(o + F->p + 4 * a, v[i][a]);
	}
	for (s = 0, i = 0; s < ns; i += len[s], s++) {
		double most = 0.0;
		for (a = 0; a < 3; a++) {
			double lo, hi;
			if (!len[s]) { sph[s][a] = 0; continue; }
			lo = hi = v[i][a];
			for (k = 1; k < len[s]; k++) { const double x = v[i + k][a]; if (x < lo) lo = x; if (x > hi) hi = x; }
			sph[s][a] = (lo + hi) / 2;
		}
		for (k = 0; k < len[s]; k++) {
			double d[3], r;
			for (a = 0; a < 3; a++) { d[a] = v[i + k][a] - sph[s][a]; d[a] *= d[a]; }
			r = py_sum3(d[0], d[1], d[2]);
			if (r > most) most = r;
		}
		sph[s][3] = most;
	}
	if (F->n >= 0) { keys_free(&keys); free(acc); free(at); free(used); }
	return bad;
}

/* ---------------------------------------------------------------- characters */
/* ghg2phg.lift_decals: which triangles of one plane bucket are prints. ix: the nl triangles of the bucket, then those of the next */
API void lsw_prints(const double (*n0)[3], const double* d, const double (*lo)[3], const double (*hi)[3], const int32_t* layer, const int32_t* mat,
                    const uint8_t* clear, const int32_t* ix, int64_t nl, int64_t nc, uint8_t* up)
{
	int64_t x, y; int a;
	for (x = 0; x < nl; x++) for (y = x + 1; y < nc; y++) {
		const int i = ix[x], j = ix[y];
		if (layer[i] == layer[j] || mat[i] == mat[j] || dot(n0[i], n0[j]) < 0.999 || fabs(d[i] - d[j]) > 1.0) continue;
		for (a = 0; a < 3; a++) if (lo[i][a] > hi[j][a] + 0.5 || lo[j][a] > hi[i][a] + 0.5) break;
		if (a < 3) continue;
		up[clear[i] != clear[j] ? (clear[i] ? i : j) : layer[i] > layer[j] ? i : j] = 1;
	}
}

/* ---- depth lifts (LSW1-PSP/tools/lifts.py) -------------------------------------------------------------------------------
 * Which surfaces lie so closely over each other that the PSP's 16-bit depth can't tell them apart, or that a lift would draw one
 * through the other, how large the area is, and whether it can be seen; and the lifts that leave the least of it wrong. */

enum { LIFT_BANDS = 12, LIFT_SLOTS = 4 };

/* seen from v, triangle ta is in front of tb. ar[k]: the area where the depth between them is less than top[k] */
struct lift_pair { int32_t ta, tb, sa, sb, vis, tie, par; float sine; float ar[LIFT_BANDS], c[3], v[3], d[2][3]; };     /* c: a place where they meet, d: two more, from there */

/* cells: alike where the floor is, wider and wider outside (a backdrop can be a thousand times as wide as the place itself). e: their edges */
struct lift_grid { double *e[3]; int n[3]; int32_t *st, *it; };

struct lift_scene {
    int64_t n, nf; const float *T, *F; const uint8_t* clear; float *lo, *hi; double* N; struct lift_grid g;
    double o[3], fa[3], fb[3]; int m[3]; int8_t* memo;                    /* lookout: what is known of places half a unit apart */
    int32_t *stamp[LIFT_SLOTS], no[LIFT_SLOTS], *mark, marks;
};

static int lift_cell(const struct lift_grid* g, double x, int k)
{
    int a = 0, b = g->n[k];
    while (b - a > 1) { const int m = (a + b) / 2; if (g->e[k][m] <= x) a = m; else b = m; }
    return a;
}

/* does the cell lie farther than r from the plane N x = d? */
static int lift_off(const struct lift_grid* g, const double* N, double d, int x, int y, int z, double r)
{
    const int at[3] = { x, y, z }; double c = -d;
    for (int k = 0; k < 3; k++) { const double p = g->e[k][at[k]], q = g->e[k][at[k] + 1]; c += N[k] * (p + q) / 2; r += fabs(N[k]) * (q - p) * .5001; }
    return fabs(c) > r;
}

/* the edges along one axis: h apart from p to q, from there on each half as wide again as the last, to a and b. -> cells */
static int lift_edges(double a, double p, double q, double b, double h, double* e)
{
    int m = 0, n = 0; double x = p, w = h;
    while (x > a && m < 200) { w *= 1.5; x -= w; m++; }
    if (e) { x = p; w = h; for (int i = m - 1; i >= 0; i--) { w *= 1.5; x -= w; e[i] = x; } }
    for (n = 0; ; n++) { x = p + n * h; if (e) e[m + n] = x; if (x > q || n > 5000) break; }
    n += m; w = h;
    while (x <= b && w < 1e12) { w *= 1.5; x += w; n++; if (e) e[n] = x; }
    return n;
}

static double lift_plane(const double* N, const float* t) { return N[0] * t[0] + N[1] * t[1] + N[2] * t[2]; }

/* the triangles at matrix m (16 numbers, row vectors) */
API void lsw_lift_world(const double* T, int64_t n, const double* m, float* out)
{
    for (int64_t i = 0; i < n * 3; i++)
        for (int k = 0; k < 3; k++) out[i * 3 + k] = (float)(T[i * 3] * m[k] + T[i * 3 + 1] * m[4 + k] + T[i * 3 + 2] * m[8 + k] + m[12 + k]);
}

/* T: n triangles, clear: those one can see through; F: nf boxes (x, X, y, Y, z, Z) of floor to walk on. T, clear and F must stay */
API struct lift_scene* lsw_lift_scene(const float* T, const uint8_t* clear, int64_t n, const float* F, int64_t nf)
{
    struct lift_scene* s = xmalloc(sizeof *s); struct lift_grid* g = &s->g; double a[3] = { 1e9, 1e9, 1e9 }, b[3] = { -1e9, -1e9, -1e9 }, h = .5; int64_t cells, i;
    memset(s, 0, sizeof *s); s->n = n; s->nf = nf; s->T = T; s->F = F; s->clear = clear;
    s->lo = xmalloc(n * 12); s->hi = xmalloc(n * 12); s->N = xmalloc(n * 24);
    for (i = 0; i < n; i++) {
        const float* t = T + 9 * i; double e[3], f[3], *N = s->N + 3 * i, l;
        for (int k = 0; k < 3; k++) {
            const float x = t[k], y = t[3 + k], z = t[6 + k], p = x < y ? x : y, q = x < y ? y : x;
            s->lo[i * 3 + k] = p < z ? p : z; s->hi[i * 3 + k] = q > z ? q : z; e[k] = (double)y - x; f[k] = (double)z - x;
            if (s->lo[i * 3 + k] < a[k]) a[k] = s->lo[i * 3 + k];
            if (s->hi[i * 3 + k] > b[k]) b[k] = s->hi[i * 3 + k];
        }
        cross3(e, f, N); l = sqrt(dot(N, N));
        for (int k = 0; k < 3; k++) N[k] = l > 1e-9 ? N[k] / l : 0;
    }
    if (!n) for (int k = 0; k < 3; k++) a[k] = b[k] = 0;
    double p[3], q[3], fa[3] = { 1e9, 1e9, 1e9 }, fb[3] = { -1e9, -1e9, -1e9 };      /* p, q: where the cells are small; fa, fb: the floor */
    for (i = 0; i < nf; i++) for (int k = 0; k < 3; k++) { if (F[i * 6 + 2 * k] < fa[k]) fa[k] = F[i * 6 + 2 * k]; if (F[i * 6 + 2 * k + 1] > fb[k]) fb[k] = F[i * 6 + 2 * k + 1]; }
    for (int k = 0; k < 3; k++) {
        p[k] = a[k]; q[k] = b[k];
        if (nf && fa[k] - 30 > a[k] && fa[k] - 30 < b[k]) p[k] = fa[k] - 30;
        if (nf && fb[k] + 30 < b[k] && fb[k] + 30 > p[k]) q[k] = fb[k] + 30;
    }
    for (;; h *= 1.3) {
        cells = 1; for (int k = 0; k < 3; k++) { const int c = (q[k] - p[k]) / h < 4000 ? lift_edges(a[k], p[k], q[k], b[k], h, NULL) : 1 << 14; cells *= c; }
        if (cells < 6000000) break;
    }
    for (int k = 0; k < 3; k++) { g->e[k] = xmalloc((lift_edges(a[k], p[k], q[k], b[k], h, NULL) + 1) * sizeof(double)); g->n[k] = lift_edges(a[k], p[k], q[k], b[k], h, g->e[k]); }
    g->st = xmalloc((cells + 2) * 4); memset(g->st, 0, (cells + 2) * 4); g->it = NULL;
    for (int pass = 0; pass < 2; pass++) {
        for (i = 0; i < n; i++) {
            int l[3], u[3]; const double* N = s->N + 3 * i; const double d = lift_plane(N, T + 9 * i);
            for (int k = 0; k < 3; k++) { l[k] = lift_cell(g, s->lo[i * 3 + k], k); u[k] = lift_cell(g, s->hi[i * 3 + k], k); }
            for (int z = l[2]; z <= u[2]; z++) for (int y = l[1]; y <= u[1]; y++) for (int x = l[0]; x <= u[0]; x++) {
                const int64_t c = ((int64_t)z * g->n[1] + y) * g->n[0] + x;
                if (lift_off(g, N, d, x, y, z, 1e-3)) continue;
                if (pass) g->it[g->st[c + 1]++] = (int32_t)i; else g->st[c + 2]++;
            }
        }
        if (!pass) { for (int64_t c = 1; c < cells + 2; c++) g->st[c] += g->st[c - 1]; g->it = xmalloc(((int64_t)g->st[cells + 1] + 1) * 4); }
    }
    s->mark = xmalloc(n * 4); memset(s->mark, 0, n * 4);
    for (int k = 0; k < LIFT_SLOTS; k++) { s->stamp[k] = xmalloc(n * 4); memset(s->stamp[k], 0, n * 4); }
    cells = 1;
    for (int k = 0; k < 3; k++) {                           /* farther than 17 from all floor none is in sight */
        const double u = a[k] - 9 > fa[k] - 17 ? a[k] - 9 : fa[k] - 17, v = b[k] + 9 < fb[k] + 17 ? b[k] + 9 : fb[k] + 17;
        s->o[k] = u; s->m[k] = v > u ? (int)((v - u) * 2) + 1 : 1; cells *= s->m[k]; s->fa[k] = fa[k] - 17; s->fb[k] = fb[k] + 17;
    }
    if (!nf || cells > 200000000) memset(s->m, 0, sizeof s->m);
    else { s->memo = xmalloc(cells); memset(s->memo, 0, cells); }
    return s;
}

API void lsw_lift_free(struct lift_scene* s)
{
    free(s->lo); free(s->hi); free(s->N); free(s->g.st); free(s->g.it); for (int k = 0; k < 3; k++) free(s->g.e[k]); free(s->mark); free(s->memo);
    for (int k = 0; k < LIFT_SLOTS; k++) free(s->stamp[k]);
    free(s);
}

/* the common part of two triangles in the plane as a polygon -> its area, c: its centre */
static double lift_common(const double p[3][2], const double t[3][2], double q[12][2], int* pn, double* c)
{
    double r[12][2], A = 0; int n = 3; memcpy(q, p, 6 * sizeof(double));
    const double s = (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]) < 0 ? -1 : 1;
    for (int k = 0; k < 3 && n; k++) {
        const double *u = t[k], *v = t[(k + 1) % 3]; int m = 0;
        for (int i = 0; i < n; i++) {
            const double *x = q[i], *y = q[(i + 1) % n];
            const double dx = s * ((v[0] - u[0]) * (x[1] - u[1]) - (v[1] - u[1]) * (x[0] - u[0])), dy = s * ((v[0] - u[0]) * (y[1] - u[1]) - (v[1] - u[1]) * (y[0] - u[0]));
            if (dx >= 0) { r[m][0] = x[0]; r[m++][1] = x[1]; }
            if ((dx >= 0) != (dy >= 0)) { const double w = dx / (dx - dy); r[m][0] = x[0] + (y[0] - x[0]) * w; r[m++][1] = x[1] + (y[1] - x[1]) * w; }
        }
        n = m; memcpy(q, r, sizeof(double) * 2 * n);
    }
    *pn = n; c[0] = c[1] = 0;
    for (int i = 1; i + 1 < n; i++) {
        const double a = ((q[i][0] - q[0][0]) * (q[i + 1][1] - q[0][1]) - (q[i][1] - q[0][1]) * (q[i + 1][0] - q[0][0])) / 2;
        A += a; for (int k = 0; k < 2; k++) c[k] += a * (q[0][k] + q[i][k] + q[i + 1][k]) / 3;
    }
    if (fabs(A) > 1e-14) { c[0] /= A; c[1] /= A; }
    return fabs(A);
}

/* the area of the polygon where the height, given at its corners, is between 0 and top */
static double lift_band(const double q[12][2], const double* h, int n, double top)
{
    double p[32][3], r[32][3], A = 0;
    for (int i = 0; i < n; i++) { p[i][0] = q[i][0]; p[i][1] = q[i][1]; p[i][2] = h[i]; }
    for (int pass = 0; pass < 2 && n; pass++) {
        int m = 0;
        for (int i = 0; i < n; i++) {
            const double *x = p[i], *y = p[(i + 1) % n], dx = pass ? top - x[2] : x[2], dy = pass ? top - y[2] : y[2];
            if (dx >= 0) memcpy(r[m++], x, sizeof *r);
            if ((dx >= 0) != (dy >= 0)) { const double w = dx / (dx - dy); for (int k = 0; k < 3; k++) r[m][k] = x[k] + (y[k] - x[k]) * w; m++; }
        }
        n = m; memcpy(p, r, sizeof(double) * 3 * n);
    }
    for (int i = 1; i + 1 < n; i++) A += ((p[i][0] - p[0][0]) * (p[i + 1][1] - p[0][1]) - (p[i][1] - p[0][1]) * (p[i + 1][0] - p[0][0])) / 2;
    return fabs(A);
}

/* two directions across v */
static void lift_across(const double* v, double* e1, double* e2)
{
    const double a = fabs(v[0]), b = fabs(v[1]), c = fabs(v[2]); double x[3] = { 0, 0, 0 };
    x[a < b ? (a < c ? 0 : 2) : (b < c ? 1 : 2)] = 1; cross3(v, x, e1); norm3(e1); cross3(v, e1, e2);
}

/* are all corners of t farther than r from the plane of n through o, on one side? */
static int lift_beyond(const double* n, const float* o, const float* t, double r)
{
    double l = 1e9, h = -1e9;
    for (int k = 0; k < 3; k++) { const double d = (t[k * 3] - o[0]) * n[0] + (t[k * 3 + 1] - o[1]) * n[1] + (t[k * 3 + 2] - o[2]) * n[2]; if (d < l) l = d; if (d > h) h = d; }
    return l > r || h < -r;
}

/* Pairs of a triangle of Q in [from, to) and one of S that overlap, seen along the middle of their normals, with a depth between
 * them of less than top[nb - 1] (top rises). S == Q: each pair once, only triangles after i or outside of the range; else tb or ta
 * of S counts from Q's number of triangles on. skip: triangles of S left out (or NULL). Of two at the same depth the one drawn later
 * (qord, sord: the triangles' places in the drawing order) is in front. -> how many there are (only `most` are written) */
API int64_t lsw_lift_pairs(struct lift_scene* S, const struct lift_scene* Q, int64_t from, int64_t to, const uint8_t* skip, const int32_t* qord, const int32_t* sord,
                           const double* top, int64_t nb, struct lift_pair* out, int64_t most)
{
    const struct lift_grid* g = &S->g; const double reach = top[nb - 1]; const int self = S == Q; int64_t m = 0;
    for (int64_t i = from; i < to; i++) {
        const double* a = Q->N + 3 * i; const float *t = Q->T + 9 * i, *lo = Q->lo + 3 * i, *hi = Q->hi + 3 * i; int l[3], u[3]; const double da0 = lift_plane(a, t); int far = 0;
        if (a[0] == 0 && a[1] == 0 && a[2] == 0) continue;
        for (int k = 0; k < 3; k++) { if (hi[k] + reach < g->e[k][0] || lo[k] - reach > g->e[k][g->n[k]]) far = 1; l[k] = lift_cell(g, lo[k] - reach, k); u[k] = lift_cell(g, hi[k] + reach, k); }
        if (far) continue;
        const int32_t mark = ++S->marks;
        for (int z = l[2]; z <= u[2]; z++) for (int y = l[1]; y <= u[1]; y++) for (int x = l[0]; x <= u[0]; x++) {
            const int64_t c = ((int64_t)z * g->n[1] + y) * g->n[0] + x;
            if (g->st[c] == g->st[c + 1] || lift_off(g, a, da0, x, y, z, reach + 1e-3)) continue;
            for (int32_t w = g->st[c]; w < g->st[c + 1]; w++) {
                const int64_t j = g->it[w]; const float* s = S->T + 9 * j; const double* b = S->N + 3 * j; const float *l2 = S->lo + 3 * j, *h2 = S->hi + 3 * j;
                if (S->mark[j] == mark) continue;
                S->mark[j] = mark;
                if ((self && (j == i || (j >= from && j < to && j < i))) || (skip && skip[j])) continue;
                if (l2[0] > hi[0] + reach || h2[0] < lo[0] - reach || l2[1] > hi[1] + reach || h2[1] < lo[1] - reach || l2[2] > hi[2] + reach || h2[2] < lo[2] - reach) continue;
                if ((b[0] == 0 && b[1] == 0 && b[2] == 0) || lift_beyond(a, t, s, reach) || lift_beyond(b, s, t, reach)) continue;
                const double ab = dot(a, b);
                for (int vn = 0; vn < 2; vn++) {            /* the two ways to look at two planes that meet at an angle */
                    const double sg = (ab < 0 ? -1 : 1) * (vn ? -1 : 1); double v[3], e1[3], e2[3], p[3][2], q[3][2], pq[12][2], cc[2], hh[12], hm = 0, db = 0; int pn, tie;
                    if (vn && fabs(ab) > .9) break;
                    for (int k = 0; k < 3; k++) v[k] = a[k] + sg * b[k];
                    if (dot(v, v) < 1e-12) continue;
                    norm3(v); lift_across(v, e1, e2);
                    for (int k = 0; k < 3; k++) {           /* places are counted from t's first corner */
                        double x1[3], x2[3];
                        for (int f = 0; f < 3; f++) { x1[f] = (double)t[k * 3 + f] - t[f]; x2[f] = (double)s[k * 3 + f] - t[f]; }
                        p[k][0] = dot(x1, e1); p[k][1] = dot(x1, e2); q[k][0] = dot(x2, e1); q[k][1] = dot(x2, e2);
                    }
                    if (lift_common(p, q, pq, &pn, cc) < 4e-5) continue;
                    const double av = dot(a, v), bv = dot(b, v), a1 = dot(a, e1), a2 = dot(a, e2), b1 = dot(b, e1), b2 = dot(b, e2);
                    for (int k = 0; k < 3; k++) db += ((double)s[k] - t[k]) * b[k];
                    double area = 0;
                    for (int k = 0; k < pn; k++) { hh[k] = (-pq[k][0] * a1 - pq[k][1] * a2) / av - (db - pq[k][0] * b1 - pq[k][1] * b2) / bv; if (fabs(hh[k]) > hm) hm = fabs(hh[k]); }
                    for (int k = 1; k + 1 < pn; k++) area += ((pq[k][0] - pq[0][0]) * (pq[k + 1][1] - pq[0][1]) - (pq[k][1] - pq[0][1]) * (pq[k + 1][0] - pq[0][0])) / 2;
                    area = fabs(area); tie = hm < 5e-4;
                    for (int o1 = 1; o1 >= -1; o1 -= 2) {   /* where i is nearer along v; where j is */
                        double ar[LIFT_BANDS] = { 0 }, h1[12], cw[2] = { 0, 0 }, wt = 0, dp;
                        if (tie && o1 < 0) continue;
                        if (tie) for (int k = 0; k < nb; k++) ar[k] = area;
                        else {
                            for (int k = 0; k < pn; k++) h1[k] = hh[k] * o1;
                            ar[nb - 1] = lift_band(pq, h1, pn, top[nb - 1]); if (ar[nb - 1] < 4e-5) continue;
                            for (int k = 0; k < nb - 1; k++) ar[k] = lift_band(pq, h1, pn, top[k]);
                        }
                        for (int k = 0; k < pn; k++) { const double w1 = tie ? 1 : hh[k] * o1 > 0 ? 1 / (hh[k] * o1 + .003) : .1; wt += w1; cw[0] += w1 * pq[k][0]; cw[1] += w1 * pq[k][1]; }
                        for (int k = 0; k < 2; k++) cw[k] = .8 * cw[k] / wt + .2 * cc[k];
                        const double d1 = (-cw[0] * a1 - cw[1] * a2) / av, d2 = (db - cw[0] * b1 - cw[1] * b2) / bv;
                        for (int sd = 1; sd >= -1; sd -= 2, m++) {     /* seen from v, from -v */
                            const int fr = tie ? qord[i] > sord[j] : sd * o1 > 0, si = av * sd < 0, sj = bv * sd < 0; struct lift_pair* r = out + m;
                            const int32_t ni = (int32_t)i, nj = (int32_t)(self ? j : Q->n + j);
                            if (m >= most) continue;
                            r->ta = fr ? ni : nj; r->tb = fr ? nj : ni; r->sa = fr ? si : sj; r->sb = fr ? sj : si; r->vis = -1; r->tie = tie; r->par = fabs(ab) > .985; r->sine = (float)sqrt(ab * ab < 1 ? 1 - ab * ab : 0);
                            for (int k = 0; k < LIFT_BANDS; k++) r->ar[k] = (float)ar[k];
                            dp = sd > 0 ? (d1 > d2 ? d1 : d2) : (d1 < d2 ? d1 : d2);
                            int f1 = 0, f2 = 0; double m1 = -1, m2 = -1;          /* most of the way to its farthest corner, and to the one farthest from that */
                            for (int k = 0; k < pn; k++) { const double x = pq[k][0] - cw[0], y = pq[k][1] - cw[1], w = x * x + y * y; if (w > m1) { m1 = w; f1 = k; } }
                            for (int k = 0; k < pn; k++) { const double x = pq[k][0] - pq[f1][0], y = pq[k][1] - pq[f1][1], w = x * x + y * y; if (w > m2) { m2 = w; f2 = k; } }
                            for (int z = 0; z < 2; z++) {
                                const double x = .7 * (pq[z ? f2 : f1][0] - cw[0]), y = .7 * (pq[z ? f2 : f1][1] - cw[1]), g1 = (-x * a1 - y * a2) / av, g2 = (-x * b1 - y * b2) / bv, g = sd > 0 ? (d1 + g1 > d2 + g2 ? d1 + g1 : d2 + g2) : (d1 + g1 < d2 + g2 ? d1 + g1 : d2 + g2);
                                for (int k = 0; k < 3; k++) r->d[z][k] = (float)(x * e1[k] + y * e2[k] + v[k] * (g - dp));
                            }
                            for (int k = 0; k < 3; k++) { r->v[k] = (float)(v[k] * sd); r->c[k] = (float)(t[k] + cw[0] * e1[k] + cw[1] * e2[k] + v[k] * (dp + sd * 1e-3)); }
                        }
                    }
                }
            }
        }
    }
    return m;
}

/* how far a ray goes from o along d, at most L */
static double lift_ray(struct lift_scene* s, int slot, const uint8_t* skip, const double* o, const double* d, double L)
{
    const struct lift_grid* g = &s->g; int c[3], sg[3]; double tm[3], t = 0, best = L; int32_t* stamp = s->stamp[slot]; const int32_t no = ++s->no[slot];
    if (!s->n) return L;
    for (int k = 0; k < 3; k++) {                           /* c -1, n: outside */
        const double* e = g->e[k]; const int n = g->n[k]; sg[k] = d[k] > 0 ? 1 : -1; c[k] = o[k] < e[0] ? -1 : o[k] >= e[n] ? n : lift_cell(g, o[k], k);
        tm[k] = fabs(d[k]) < 1e-12 || (d[k] > 0 ? c[k] >= n : c[k] < 0) ? 1e30 : (e[d[k] > 0 ? c[k] + 1 : c[k]] - o[k]) / d[k];
    }
    while (t <= best) {
        int in = 1;
        for (int k = 0; k < 3; k++) {
            if ((c[k] < 0 && sg[k] < 0) || (c[k] >= g->n[k] && sg[k] > 0)) return best;
            if (c[k] < 0 || c[k] >= g->n[k]) in = 0;
        }
        if (in) {
            const int64_t x = ((int64_t)c[2] * g->n[1] + c[1]) * g->n[0] + c[0];
            for (int32_t i = g->st[x]; i < g->st[x + 1]; i++) {
                const int32_t j = g->it[i]; const float* q = s->T + 9 * (int64_t)j; double e1[3], e2[3], p[3], r[3], f[3], det, u, v, w;
                if (stamp[j] == no || s->clear[j] || (skip && skip[j])) continue;
                stamp[j] = no;
                for (int k = 0; k < 3; k++) { e1[k] = (double)q[3 + k] - q[k]; e2[k] = (double)q[6 + k] - q[k]; f[k] = o[k] - q[k]; }
                cross3(d, e2, p); det = dot(e1, p); if (fabs(det) < 1e-12) continue;
                u = dot(f, p) / det; if (u < 0 || u > 1) continue;
                cross3(f, e1, r); v = dot(d, r) / det; if (v < 0 || u + v > 1) continue;
                w = dot(e2, r) / det; if (w > 1e-5 && w < best) best = w;
            }
        }
        const int k = tm[0] < tm[1] ? (tm[0] < tm[2] ? 0 : 2) : (tm[1] < tm[2] ? 1 : 2); t = tm[k]; if (t >= 1e30) break; c[k] += sg[k];
        tm[k] = sg[k] > 0 ? (c[k] >= g->n[k] ? 1e30 : (g->e[k][c[k] + 1] - o[k]) / d[k]) : c[k] < 0 ? 1e30 : (g->e[k][c[k]] - o[k]) / d[k];
    }
    return best;
}

/* down, and 8 ways around at each of .5, .9, 1.25 from it (written out: a platform's own sines differ in the last digit) */
static const double LIFT_DOWN[25][3] = {
    {0.0000, -1.0000, 0.0000}, {0.4207, -0.8776, 0.2298}, {0.1350, -0.8776, 0.4600}, {-0.2298, -0.8776, 0.4207},
    {-0.4600, -0.8776, 0.1350}, {-0.4207, -0.8776, -0.2298}, {-0.1350, -0.8776, -0.4600}, {0.2298, -0.8776, -0.4207},
    {0.4600, -0.8776, -0.1350}, {0.4869, -0.6216, 0.6136}, {-0.0896, -0.6216, 0.7782}, {-0.6136, -0.6216, 0.4869},
    {-0.7782, -0.6216, -0.0896}, {-0.4869, -0.6216, -0.6136}, {0.0896, -0.6216, -0.7782}, {0.6136, -0.6216, -0.4869},
    {0.7782, -0.6216, 0.0896}, {0.2992, -0.3153, 0.9006}, {-0.4252, -0.3153, 0.8484}, {-0.9006, -0.3153, 0.2992},
    {-0.8484, -0.3153, -0.4252}, {-0.2992, -0.3153, -0.9006}, {0.4252, -0.3153, -0.8484}, {0.9006, -0.3153, -0.2992},
    {0.8484, -0.3153, 0.4252} };
/* along the first axis and around it */
static const double LIFT_OUT[13][3] = {
    {1.0000, 0.0000, 0.0000}, {0.9394, 0.3221, 0.1176}, {0.9394, -0.2629, 0.2202}, {0.9394, -0.0592, -0.3377},
    {0.7074, 0.6203, 0.3389}, {0.7074, 0.0167, 0.7066}, {0.7074, -0.6036, 0.3678}, {0.7074, -0.6203, -0.3389},
    {0.7074, -0.0167, -0.7066}, {0.7074, 0.6036, -0.3678}, {0.4267, 0.4102, 0.8060}, {0.4267, -0.9032, -0.0477},
    {0.4267, 0.4929, -0.7583} };

/* is floor to walk on in sight from c? */
static int lift_lookout(struct lift_scene* s, int slot, const double* c)
{
    int64_t x = 0; int k, f = 0; int8_t* known = NULL;
    for (k = 0; k < 3; k++) if (c[k] < s->fa[k] || c[k] > s->fb[k]) return 0;
    for (k = 2; k >= 0; k--) { const double i = floor((c[k] - s->o[k]) * 2); if (i < 0 || i >= s->m[k]) break; x = x * s->m[k] + (int64_t)i; }
    double at[3] = { c[0], c[1], c[2] };
    if (k < 0) {
        known = s->memo + x; if (*known) return *known - 1;
        for (k = 0; k < 3; k++) at[k] = s->o[k] + (floor((c[k] - s->o[k]) * 2) + .5) / 2;       /* the middle of the place: whoever asks first gets the same answer */
    }
    for (int i = 0; i < 25 && !f; i++) {
        const double L = lift_ray(s, slot, NULL, at, LIFT_DOWN[i], 16); double q[3];
        if (L >= 16) continue;
        for (k = 0; k < 3; k++) q[k] = at[k] + LIFT_DOWN[i][k] * L;
        for (int64_t j = 0; j < s->nf && !f; j++) { const float* F = s->F + 6 * j; f = F[0] <= q[0] && F[1] >= q[0] && F[2] - .35 <= q[1] && F[3] + .35 >= q[1] && F[4] <= q[2] && F[5] >= q[2]; }
    }
    if (known) *known = (int8_t)(f + 1);
    return f;
}

/* Sets vis of the pairs idx[]: can a camera see the place, that is, does a ray get a unit away from it, to where floor to walk on is in
 * sight? Q: more triangles that are in the way (or NULL), skip: those of S that are not. slot: one per thread at work on S */
API void lsw_lift_seen(struct lift_scene* S, struct lift_scene* Q, const uint8_t* skip, struct lift_pair* P, const int32_t* idx, int64_t n, int64_t slot)
{
    static const double AT[3] = { 8.5, 4.5, 2 };
    for (int64_t h = 0; h < n; h++) {
        struct lift_pair* q = P + idx[h]; const double v[3] = { q->v[0], q->v[1], q->v[2] }; double e1[3], e2[3]; int open = 0;
        lift_across(v, e1, e2);
        for (int r = 0; r < 39 && !open; r++) {
            const int at = r / 13; const double o[3] = { q->c[0] + (at ? q->d[at - 1][0] : 0), q->c[1] + (at ? q->d[at - 1][1] : 0), q->c[2] + (at ? q->d[at - 1][2] : 0) };
            double d[3], L; for (int k = 0; k < 3; k++) d[k] = v[k] * LIFT_OUT[r % 13][0] + e1[k] * LIFT_OUT[r % 13][1] + e2[k] * LIFT_OUT[r % 13][2];
            L = Q ? lift_ray(Q, (int)slot, NULL, o, d, 9) : 9; if (L < 1) continue;
            L = lift_ray(S, (int)slot, skip, o, d, L); if (L < 1) continue;
            if (!S->nf) open = 1;
            for (int z = 0; z < 3 && !open; z++) if (AT[z] < L) { double c[3]; for (int k = 0; k < 3; k++) c[k] = o[k] + d[k] * AT[z]; open = lift_lookout(S, (int)slot, c); }
        }
        q->vis = open;
    }
}

/* ---- pictures: where the lifts still leave the wrong surface in front (LSW1-PSP/tools/liftlab.py, when the tables are made) ---- */
struct lift_hit { int32_t s, r, ss, sr, need, at, dir; float area, gap, d, p[3], thick; int32_t far; };      /* shown and right triangle, the side seen of each, what r needs over s; view; a point of r where it is so; what of the area is no thin line */
struct lift_wrong { int32_t s, r, x, y, later, key; double qs, qr; };
struct lift_view { double C[3], A[9], f, K; int N; float *zb, *tz, *tq; int32_t *psp, *tru; };

static int pic_setup(const float* t, const struct lift_view* w, double E[3][3], int bb[4])
{
    double v[3][3], lo[2] = { 1e9, 1e9 }, hi[2] = { -1e9, -1e9 }; const double c = w->N / 2.0; int in = 0;
    for (int i = 0; i < 3; i++) {
        const double p[3] = { t[i * 3] - w->C[0], t[i * 3 + 1] - w->C[1], t[i * 3 + 2] - w->C[2] };
        for (int k = 0; k < 3; k++) v[i][k] = p[0] * w->A[k * 3] + p[1] * w->A[k * 3 + 1] + p[2] * w->A[k * 3 + 2];
        in += v[i][2] > .1; for (int k = 0; k < 2; k++) v[i][k] = v[i][k] * w->f + c * v[i][2];
    }
    if (!in) return 0;
    bb[0] = bb[1] = 0; bb[2] = bb[3] = w->N - 1;
    if (in == 3) {
        for (int i = 0; i < 3; i++) for (int k = 0; k < 2; k++) { const double s = v[i][k] / v[i][2]; if (s < lo[k]) lo[k] = s; if (s > hi[k]) hi[k] = s; }
        if (hi[0] < 0 || hi[1] < 0 || lo[0] > w->N || lo[1] > w->N) return 0;
        for (int k = 0; k < 2; k++) {                           /* the pixels whose middle (.5) can be inside; none: too small to be seen */
            const double a = lo[k] - .5 - 1e-6, b = hi[k] - .5 + 1e-6;
            if (a > 0) bb[k] = (int)ceil(a);
            if (b < w->N - 1) bb[2 + k] = (int)floor(b);
            if (bb[k] > bb[2 + k]) return 0;
        }
    }
    for (int i = 0; i < 3; i++) cross3(v[(i + 1) % 3], v[(i + 2) % 3], E[i]);
    const double det = dot(v[0], E[0]); if (fabs(det) < 1e-12) return 0;
    for (int i = 0; i < 3; i++) for (int k = 0; k < 3; k++) E[i][k] /= det;
    return 1;
}

/* Which of n balls (x, y, z from the middle of what is looked at, radius r) a cone may touch: its tip `back` away from the middle in the direction `to`, looking the
 * other way (tg > 0), or along `to` itself (tg 0). Rough, and never too few: each is tested again. */
static void pic_near(const float* restrict x, const float* restrict y, const float* restrict z, const float* restrict r, int64_t n, const double to[3], double back, double tg, double c1, double far, uint8_t* restrict out)
{
    const float s = tg > 0 ? -1 : 1, a = (float)to[0], b = (float)to[1], c = (float)to[2], h = (float)back, g = (float)tg, k = (float)c1, e = (float)far;
    for (int64_t i = 0; i < n; i++) {
        const float px = x[i] - a * h, py = y[i] - b * h, pz = z[i] - c * h, l = s * (px * a + py * b + pz * c), m = .05f + 2e-3f * r[i], q = (l > 0 ? l : 0) * g + r[i] * k + m;
        out[i] = (l >= -r[i] - m) & (l - r[i] <= e + m) & (px * px + py * py + pz * pz - l * l <= q * q);
    }
}

/* From where to where a row of the picture can be inside the triangle: never too narrow (what is there is tested pixel by pixel), and most of the box of a long
 * triangle that lies across is left out. */
static void pic_row(const double E[3][3], double py, const int bb[4], int* from, int* to)
{
    double lo = bb[0], hi = bb[2];
    for (int k = 0; k < 3; k++) {
        const double a = E[k][0], u = E[k][1] * py, b = u + E[k][2]; double at, by;
        if (fabs(a) < 1e-300) continue;
        at = -b / a - .5; by = 1 + 1e-13 * (fabs(u) + fabs(E[k][2])) / fabs(a);      /* what rounding can do to the test */
        if (a > 0) { if (at - by > lo) lo = at - by; } else if (at + by < hi) hi = at + by;
    }
    if (!(lo <= hi)) { *from = 0; *to = -1; return; }
    *from = (int)lo; *to = (int)hi;
}

/* One look at each of the balls (C, R) from around: 8 ways about turned by `turn` degrees at the two heights el, from the distances ds. T: n triangles in drawing
 * order, N: normals, part: what belongs together, clear: 1 see-through, one: 0 both sides are drawn, 1/2 only the one along/against the normal, lift: of both sides,
 * extra: 1 not there on the PS2 (drawn a second time). near: near clip. ways: for each ball the pictures to take, a bit each: direction * 4 + number of the distance (four at most), or 0: all. S: the scene at rest (what floor is in sight). -> hits */
API int64_t lsw_lift_pictures(struct lift_scene* S, int64_t n, const float* T, const double* N3, const int32_t* part, const uint8_t* clear, const uint8_t* one, const uint8_t* extra, const uint8_t* lift,
    const double* C, const double* R, int64_t nc, double turn, const double* el, const double* ds, int64_t nd, double near, const uint64_t* ways, struct lift_hit* out, int64_t most, int64_t slot)
{
    const double K = near * 65536, K24 = .021 * 16777216, B = 8 * near / .5, EPS = 1.5e-3; int64_t m = 0; enum { MAXN = 330, H = 16384 };
    float *zb = xmalloc(MAXN * MAXN * 4), *tz = xmalloc(MAXN * MAXN * 4), *tq = xmalloc(MAXN * MAXN * 4); int32_t *psp = xmalloc(MAXN * MAXN * 4), *tru = xmalloc(MAXN * MAXN * 4), *cov = xmalloc(MAXN * MAXN * 4), *box = xmalloc(n * 4 + 4), *sel = xmalloc(n * 4 + 4), *hash = xmalloc(H * 4);
    float *cen = xmalloc(n * 16 + 16); struct lift_view w; memset(hash, -1, H * 4); uint8_t* mark = xmalloc(MAXN * MAXN); memset(mark, 0, MAXN * MAXN); struct lift_wrong* wl = 0; int64_t nw = 0, mw = 0;
    for (int64_t i = 0; i < n; i++) { float r = 0; for (int k = 0; k < 3; k++) cen[i * 4 + k] = (T[i * 9 + k] + T[i * 9 + 3 + k] + T[i * 9 + 6 + k]) / 3; for (int c = 0; c < 3; c++) { float d = 0; for (int k = 0; k < 3; k++) { const float e = T[i * 9 + c * 3 + k] - cen[i * 4 + k]; d += e * e; } if (d > r) r = d; } cen[i * 4 + 3] = sqrtf(r) * 1.0001f; }
    float *fx = xmalloc(n * 4 + 4), *fy = xmalloc(n * 4 + 4), *fz = xmalloc(n * 4 + 4), *fr = xmalloc(n * 4 + 4); uint8_t* near_ = xmalloc(n + 1);
    for (int64_t t = 0; t < nc; t++) {
        const double *c = C + 3 * t, r = R[t], reach = ds[nd - 1] + r + 2.5; int64_t nb = 0;
        for (int64_t i = 0; i < n; i++) { const float* q = cen + 4 * i; const double x = q[0] - c[0], y = q[1] - c[1], z = q[2] - c[2], l = reach + r + q[3]; if (x * x + y * y + z * z < l * l) { fx[nb] = (float)x; fy[nb] = (float)y; fz[nb] = (float)z; fr[nb] = q[3]; box[nb++] = (int32_t)i; } }
        for (int dir = 0; dir < 16; dir++) {
            const int which = ways ? (int)(ways[t] >> dir * 4 & 15) : 15; if (!which) continue;
            const double a = (dir / 2 * 45 + turn) * .017453292519943295, e = el[dir % 2] * .017453292519943295, to[3] = { cos(e) * cos(a), sin(e), cos(e) * sin(a) }; double *u = w.A, *v = w.A + 3, *z = w.A + 6, st[3], up[3] = { 0, 1, 0 }, open = reach, last[8]; int did = 0;
            for (int k = 0; k < 3; k++) { z[k] = -to[k]; st[k] = c[k] + to[k] * r * 1.02; }
            cross3(up, z, u); norm3(u); cross3(z, u, v);
            pic_near(fx, fy, fz, fr, nb, to, r * 1.02, 0, 1, 1e9, near_);
            for (int64_t j = 0; j < nb; j++) if (near_[j]) {    /* how far away one can go that way */
                const float* q = T + 9 * (int64_t)box[j]; const float* b = cen + 4 * (int64_t)box[j]; double e1[3], e2[3], p[3], g[3], f[3], det, x, y, l;
                if (clear[box[j]]) continue;
                for (int k = 0; k < 3; k++) f[k] = b[k] - st[k];
                l = dot(f, to); if (dot(f, f) - l * l > (double)b[3] * b[3] || l < -b[3]) continue;
                for (int k = 0; k < 3; k++) { e1[k] = (double)q[3 + k] - q[k]; e2[k] = (double)q[6 + k] - q[k]; f[k] = st[k] - q[k]; }
                cross3(to, e2, p); det = dot(e1, p); if (fabs(det) < 1e-12) continue;
                x = dot(f, p) / det; if (x < 0 || x > 1) continue;
                cross3(f, e1, g); y = dot(to, g) / det; if (y < 0 || x + y > 1) continue;
                l = dot(e2, g) / det; if (l > 1e-4 && l < open) open = l;
            }
            open += r - .1;
            for (int64_t h = 0; h < nd; h++) {
                double d = ds[h] < r + .6 ? r + .6 : ds[h]; int skip = 0; if (d > open) d = open;
                for (int k = 0; k < did; k++) skip |= fabs(d - last[k]) < .8;
                if (d < 1.2 || skip) continue;
                last[did++] = d; if (!(which >> h & 1)) continue;
                for (int k = 0; k < 3; k++) w.C[k] = c[k] + to[k] * d;
                if (S->nf && !lift_lookout(S, (int)slot, w.C)) continue;
                const double wide = 2 * r / (d / 415.0), tg = r / d * 1.42, c1 = sqrt(1 + tg * tg), dmax = d + r + 2; w.N = wide < 48 ? 48 : wide > MAXN ? MAXN : (int)wide; w.f = w.N / 2 / (r / d);
                const int N = w.N, N2 = N * N; const int64_t m0 = m; const double px2 = (2 * r / N) * (2 * r / N); int64_t ns = 0;
                pic_near(fx, fy, fz, fr, nb, to, d, tg, c1, d + r + 3, near_);
                for (int64_t j = 0; j < nb; j++) if (near_[j]) {
                    const float* q = cen + 4 * (int64_t)box[j]; const double p[3] = { q[0] - w.C[0], q[1] - w.C[1], q[2] - w.C[2] }, l = dot(p, z), l2 = dot(p, p) - l * l;
                    if (l < -q[3] || l - q[3] > d + r + 3 || (l2 > 0 ? sqrt(l2) : 0) > (l > 0 ? l : 0) * tg + q[3] * c1) continue;
                    sel[ns++] = box[j];
                }
                for (int i = 0; i < N2; i++) { zb[i] = -1e9f; tz[i] = -1; tq[i] = 0; psp[i] = tru[i] = cov[i] = -1; }
#define PIC_WRONG(sh_, ri_, qs_, qr_, later_, x0_, y0_, key_) do { if (nw == mw) wl = realloc(wl, (mw = mw * 2 + 4096) * sizeof *wl); if (!wl) abort(); wl[nw++] = (struct lift_wrong){ (sh_), (ri_), (x0_), (y0_), (later_), (key_), (qs_), (qr_) }; } while (0)
#define PIC_HIT(sh_, ri_, qs_, qr_, later_, x0_, y0_, thick_) do { \
    const int s_ = (sh_), r_ = (ri_); const double g_ = 1 / (qs_) - 1 / (qr_), k_ = ((later_) ? 0 : 1) + K * ((qs_) - (qr_)); int nd_ = (int)ceil(k_ / (1 + B * (qr_)) - 1e-9), x_, sds_, sdr_; \
    if (s_ == r_ || fabs(g_) < EPS || 1 / (qr_) > dmax) break; \
    { const float *t_ = T + 9 * (int64_t)s_; const double* m_ = N3 + 3 * (int64_t)s_; sds_ = m_[0] * (w.C[0] - t_[0]) + m_[1] * (w.C[1] - t_[1]) + m_[2] * (w.C[2] - t_[2]) <= 0; } \
    { const float *t_ = T + 9 * (int64_t)r_; const double* m_ = N3 + 3 * (int64_t)r_; sdr_ = m_[0] * (w.C[0] - t_[0]) + m_[1] * (w.C[1] - t_[1]) + m_[2] * (w.C[2] - t_[2]) <= 0; } \
    x_ = (int)(((uint32_t)s_ * 2654435761u ^ (uint32_t)r_ * 40503u ^ (uint32_t)(nd_ + 64) * 7919u) % H); \
    while (hash[x_] >= 0 && !(out[hash[x_]].s == s_ && out[hash[x_]].r == r_ && out[hash[x_]].need == nd_)) x_ = (x_ + 1) % H; \
    if (hash[x_] < 0) { if (m >= most || m - m0 >= H / 2) break; hash[x_] = (int32_t)m; out[m++] = (struct lift_hit){ s_, r_, sds_, sdr_, nd_, (int32_t)t, dir, 0, 0, (float)d, { 0, 0, 0 }, 0, (int32_t)h }; } \
    { struct lift_hit* o_ = out + hash[x_]; o_->area += (float)px2; if (thick_) o_->thick += (float)px2; if (fabs(g_) > o_->gap) { o_->gap = (float)fabs(g_); for (int c_ = 0; c_ < 3; c_++) o_->p[c_] = (float)(w.C[c_] + (z[c_] + ((x0_) + .5 - N / 2.0) / w.f * u[c_] + ((y0_) + .5 - N / 2.0) / w.f * v[c_]) / (qr_)); } } } while (0)
                for (int pass = 0; pass < 2; pass++) {
                    if (pass) for (int i = 0; i < N2; i++) if (psp[i] >= 0 && tru[i] >= 0 && psp[i] != tru[i] && part[psp[i]] != part[tru[i]] && tq[i] > 0) {
                        const float* q = T + 9 * (int64_t)psp[i]; const double *g = N3 + 3 * (int64_t)psp[i]; double x = 0, y = 0; int m1 = 0, m2 = 0; const int px = i % N, py = i / N;
                        for (int b = py - 1; b <= py + 1; b++) for (int a2 = px - 1; a2 <= px + 1; a2++) if (a2 >= 0 && b >= 0 && a2 < N && b < N) {      /* an edge up to a pixel beside its place is as good */
                            const int j = b * N + a2; m1 |= tru[j] >= 0 && part[tru[j]] == part[psp[i]]; m2 |= psp[j] >= 0 && part[psp[j]] == part[tru[i]]; }
                        if (m1 && m2) continue;
                        for (int k = 0; k < 3; k++) { x += (q[k] - w.C[k]) * g[k]; y += (z[k] + (px + .5 - N / 2.0) / w.f * u[k] + (py + .5 - N / 2.0) / w.f * v[k]) * g[k]; }
                        if (fabs(y) < 1e-6 || x / y <= 0) continue;
                        if (x / y - 1 / tq[i] < EPS) continue;
                        PIC_WRONG(psp[i], tru[i], y / x, tq[i], tru[i] > psp[i], px, py, -1);
                    }
                    for (int64_t j = 0; j < ns; j++) {
                        const int i = sel[j]; const float* q = T + 9 * (int64_t)i; const double* g = N3 + 3 * (int64_t)i; double E[3][3], q0[3]; int bb[4];
                        if (clear[i] != pass) continue;
                        const int sd = g[0] * (w.C[0] - q[0]) + g[1] * (w.C[1] - q[1]) + g[2] * (w.C[2] - q[2]) <= 0; if (one[i] && one[i] != sd + 1) continue;
                        if (!pic_setup(q, &w, E, bb)) continue;
                        const double la = lift[2 * i + sd], lb = la * B; for (int k = 0; k < 3; k++) q0[k] = E[0][k] + E[1][k] + E[2][k];
                        for (int y = bb[1]; y <= bb[3]; y++) { int x0, x1; pic_row(E, y + .5, bb, &x0, &x1); for (int x = x0; x <= x1; x++) {
                            const double px = x + .5, py = y + .5; const int o = y * N + x;
                            if (E[0][0] * px + E[0][1] * py + E[0][2] < 0 || E[1][0] * px + E[1][1] * py + E[1][2] < 0 || E[2][0] * px + E[2][1] * py + E[2][2] < 0) continue;
                            const double qq = q0[0] * px + q0[1] * py + q0[2]; if (qq <= 0 || qq > 10) continue;
                            const double z_ = K * qq + la + lb * qq, y_ = K24 * qq;
                            if (!pass) {                        /* what is there is a whole number: rounded down it is as high as that or not, as before */
                                if (z_ >= zb[o]) { zb[o] = (float)floor(z_); psp[o] = i; }
                                if (y_ >= tz[o] && !extra[i]) { tz[o] = (float)floor(y_); tq[o] = (float)qq; tru[o] = i; }
                                continue;
                            }
                            const float zz = (float)floor(z_), z24 = (float)floor(y_);
                            if (extra[i] && zz >= zb[o] && z24 >= tz[o]) cov[o] = part[i];      /* a see-through one, drawn a second time: it is to be seen here */
                            else if (tru[o] >= 0 && psp[o] >= 0 && (extra[i] ? zz >= zb[o] : cov[o] != part[i]) && (zz >= zb[o]) != (z24 >= tz[o])) {
                                const int shown = zz >= zb[o]; int beside = 0;
                                if (fabs(1 / qq - 1 / tq[o]) < EPS) continue;
                                for (int b = y - 1; b <= y + 1; b++) for (int a2 = x - 1; a2 <= x + 1; a2++) if (a2 >= 0 && b >= 0 && a2 < N && b < N && tru[b * N + a2] >= 0) { const double q2 = q0[0] * (a2 + .5) + q0[1] * (b + .5) + q0[2]; beside |= ((float)floor(K24 * q2) >= tz[b * N + a2]) == shown; }
                                if (beside) continue;
                                if (shown) PIC_WRONG(i, tru[o], qq, tq[o], 0, x, y, part[i]);
                                else {                          /* behind what is drawn there: that lies too near */
                                    const float* q3 = T + 9 * (int64_t)psp[o]; const double* g3 = N3 + 3 * (int64_t)psp[o]; double a3 = 0, b3 = 0;
                                    for (int k = 0; k < 3; k++) { a3 += (q3[k] - w.C[k]) * g3[k]; b3 += (z[k] + (px - N / 2.0) / w.f * u[k] + (py - N / 2.0) / w.f * v[k]) * g3[k]; }
                                    if (fabs(b3) > 1e-6 && a3 / b3 > 0) PIC_WRONG(psp[o], i, b3 / a3, qq, 1, x, y, part[i]);
                                }
                            }
                        } }
                    }
                }
                /* what is wrong at two by two pixels at least is a place, the rest thin lines where two surfaces meet */
                for (int64_t a1 = 0, b1; a1 < nw; a1 = b1) {
                    for (b1 = a1; b1 < nw && wl[b1].key == wl[a1].key; b1++) mark[wl[b1].y * N + wl[b1].x] = 1;
                    for (int64_t j = a1; j < b1; j++) {
                        const struct lift_wrong* q = wl + j; int thick = 0;
                        for (int k = 0; k < 4 && !thick; k++) { const int x = q->x - (k & 1), y = q->y - (k >> 1); thick = x >= 0 && y >= 0 && x + 1 < N && y + 1 < N && mark[y * N + x] && mark[y * N + x + 1] && mark[(y + 1) * N + x] && mark[(y + 1) * N + x + 1]; }
                        PIC_HIT(q->s, q->r, q->qs, q->qr, q->later, q->x, q->y, thick);
                    }
                    for (int64_t j = a1; j < b1; j++) mark[wl[j].y * N + wl[j].x] = 0;
                }
                nw = 0; if (m > m0) memset(hash, -1, H * 4);
            }
        }
    }
    free(zb); free(tz); free(tq); free(psp); free(tru); free(cov); free(box); free(sel); free(hash); free(cen); free(mark); free(wl); free(fx); free(fy); free(fz); free(fr); free(near_);
    return m;
}

/* what of the polygon q (n corners) lies on the side N x >= d -> its corners */
static int lift_clip(double q[40][3], int n, const double* N, double d)
{
    double r[40][3]; int m = 0;
    for (int i = 0; i < n; i++) {
        const double *x = q[i], *y = q[(i + 1) % n], a = dot(N, x) - d, b = dot(N, y) - d;
        if (a >= 0) memcpy(r[m++], x, sizeof *r);
        if ((a > 0 && b < 0) || (a < 0 && b > 0)) { const double f = a / (a - b); for (int k = 0; k < 3; k++) r[m][k] = x[k] + (y[k] - x[k]) * f; m++; }
        if (m > 36) break;
    }
    memcpy(q, r, sizeof *r * m); return m;
}

static double lift_area(double q[40][3], int n)
{
    double s[3] = { 0, 0, 0 };
    for (int i = 1; i + 1 < n; i++) { double a[3], b[3], c[3]; for (int k = 0; k < 3; k++) { a[k] = q[i][k] - q[0][k]; b[k] = q[i + 1][k] - q[0][k]; } cross3(a, b, c); for (int k = 0; k < 3; k++) s[k] += c[k]; }
    return n < 3 ? 0 : sqrt(dot(s, s)) / 2;
}

/* What part of that of triangle t which the triangles x[0 .. nx) lie over (each on its side: 0 along its normal, 1 against) is in the polygons: P their
 * corners, np how many each has. T: all triangles -> out[0 .. nx) */
API void lsw_lift_share(const float* T, int64_t t, const int64_t* x, const uint8_t* side, int64_t nx, const double* P, const int32_t* np, int64_t n, double* out)
{
    double O[40][3], N[3], e1[3], e2[3]; for (int i = 0; i < 9; i++) O[i / 3][i % 3] = T[t * 9 + i];
    for (int k = 0; k < 3; k++) { e1[k] = O[1][k] - O[0][k]; e2[k] = O[2][k] - O[0][k]; } cross3(e1, e2, N); norm3(N);
    for (int64_t h = 0; h < nx; h++) {
        double X[3][3], H[4][4], c[3], q[40][3], all, some = 0; int m = 3, g = 0; const double* p = P;
        for (int i = 0; i < 9; i++) X[i / 3][i % 3] = T[x[h] * 9 + i];
        for (int k = 0; k < 3; k++) { e1[k] = X[1][k] - X[0][k]; e2[k] = X[2][k] - X[0][k]; } cross3(e1, e2, H[0]); norm3(H[0]);
        if (!side[h]) for (int k = 0; k < 3; k++) H[0][k] = -H[0][k];      /* under it */
        H[0][3] = dot(H[0], X[0]); g = 1;
        for (int i = 0; i < 3; i++) {
            for (int k = 0; k < 3; k++) { e1[k] = X[(i + 1) % 3][k] - X[i][k]; c[k] = X[(i + 2) % 3][k] - X[i][k]; }
            cross3(e1, N, H[g]); double l = sqrt(dot(H[g], H[g])); if (l < 1e-12) { g = -1; break; }
            if (dot(H[g], c) < 0) l = -l;
            for (int k = 0; k < 3; k++) H[g][k] /= l;
            H[g][3] = dot(H[g], X[i]); g++;
        }
        out[h] = 0; if (g < 0) continue;
        memcpy(q, O, sizeof(double) * 9); for (int i = 0; i < g && m > 2; i++) m = lift_clip(q, m, H[i], H[i][3]);
        all = lift_area(q, m); if (all < 1e-9) continue;
        for (int64_t j = 0; j < n; j++) {
            m = np[j] > 36 ? 36 : np[j]; memcpy(q, p, sizeof(double) * 3 * m); p += 3 * np[j];
            for (int i = 0; i < g && m > 2; i++) m = lift_clip(q, m, H[i], H[i][3]);
            some += lift_area(q, m);
        }
        out[h] = some / all < 1 ? some / all : 1;
    }
}

/* Lifts n[0 .. nv) that leave the least wrong. Edge e: what a[e] is needs the more over b[e]: w[e][k] counts as wrong where
 * n[a] - n[b] < need[k]. A lift itself costs high[0 .. cap], and still if it is not the one to start from. fixed: these stay. A variable goes up or down and takes along the neighbours
 * that would lose by it, as long as less is wrong altogether; at last many at once (lift_jump). n: what to start from. -> what is left wrong */
static double lift_cost(const float* w, const int32_t* need, int64_t nb, int d) { double s = 0; for (int64_t k = 0; k < nb; k++) if (d < need[k]) s += w[k]; return s; }

/* The best joint move of lsw_lift_solve(): of all sets of variables that go up (or down) by the same, the one that gains most, as a minimum cut
 * (Dinic). Cost of edge e at each difference: tab. What a cut cannot hold (two that are wrong now, right if either one moved) is taken for a
 * little worse than it is, so what is found gains at least what it seems to -> what is gained */
struct lift_arc { int32_t to, next; double c; };
#define LIFT_OWN(i, v) (high[(v) < 0 ? 0 : (v) > cap ? cap : (v)] + ((v) != home[i] ? still : 0))      /* what the lift v of variable i costs by itself */
static double lift_jump(int64_t nv, int64_t ne, const int32_t* a, const int32_t* b, const double* tab, int hi, int wide, const uint8_t* fixed, const double* high, double still, const int32_t* home, int64_t cap, int32_t* n, int dir)
{
#define LIFT_COST(e, d) tab[(int64_t)(e) * wide + ((d) >= hi ? 0 : (d) <= hi - wide + 1 ? wide - 1 : hi - (d))]
#define LIFT_CAN(i) (!fixed[i] && n[i] + dir >= 0 && n[i] + dir <= cap)
    const double EPS = 1e-9; double *u = xmalloc((nv + 1) * sizeof(double)), was = 0, now = 0; int32_t *head = xmalloc((nv + 1) * 4), *lev = xmalloc((nv + 1) * 4), *q = xmalloc((nv + 1) * 4), *it = xmalloc((nv + 1) * 4), *st = xmalloc((nv + 1) * 4);
    struct lift_arc* A = NULL; int64_t na = 0, ma = 0, qh, qt; const int far = dir < 0 ? -dir : dir;
    for (int64_t i = 0; i < nv; i++) { u[i] = LIFT_OWN(i, n[i] + dir) - LIFT_OWN(i, n[i]); head[i] = -1; }
    for (int64_t e = 0; e < ne; e++) {
        const int32_t i = a[e], j = b[e]; const int d = n[i] - n[j]; if (i == j || d >= hi + far) continue;
        const int ci = LIFT_CAN(i), cj = LIFT_CAN(j); if (!ci && !cj) continue;
        const double s = LIFT_COST(e, d); double x = LIFT_COST(e, d + dir), y = LIFT_COST(e, d - dir);      /* neither or both, a alone, b alone */
        if (!cj) { u[i] += x - s; continue; }
        if (!ci) { u[j] += y - s; continue; }
        if (x + y < 2 * s) { if (x > y) x = 2 * s - y; else y = 2 * s - x; }
        u[i] += x - s; u[j] += s - x; const double c = x + y - 2 * s; if (c <= 1e-12) continue;
        if (na + 2 > ma) { struct lift_arc* o = A; ma = ma ? ma * 2 : 1 << 16; A = xmalloc(ma * sizeof *A); if (o) memcpy(A, o, na * sizeof *A); free(o); }
        A[na] = (struct lift_arc){ i, head[j], c }; head[j] = (int32_t)na++; A[na] = (struct lift_arc){ j, head[i], 0 }; head[i] = (int32_t)na++;
    }
    for (int phase = 0; phase < 3000; phase++) {                    /* from all that gain to all that lose, the shortest ways first */
        int32_t stop = INT32_MAX; qh = qt = 0; memset(lev, -1, nv * 4);
        for (int64_t i = 0; i < nv; i++) if (LIFT_CAN(i) && u[i] < -EPS) { lev[i] = 0; q[qt++] = (int32_t)i; }
        while (qh < qt) {
            const int32_t i = q[qh++]; if (lev[i] >= stop) break;
            if (u[i] > EPS) { stop = lev[i]; continue; }
            for (int32_t k = head[i]; k >= 0; k = A[k].next) if (A[k].c > EPS && lev[A[k].to] < 0) { lev[A[k].to] = lev[i] + 1; q[qt++] = A[k].to; }
        }
        if (stop == INT32_MAX) break;
        memcpy(it, head, nv * 4);
        for (int64_t g = 0; g < nv; g++) while (lev[g] == 0 && u[g] < -EPS) {
            int32_t v = (int32_t)g, k; int sp = 0, there = 0;
            for (;;) {
                if (v != g && u[v] > EPS) { there = 1; break; }
                for (k = it[v]; k >= 0; k = A[k].next) if (A[k].c > EPS && lev[A[k].to] == lev[v] + 1) break;
                it[v] = k;
                if (k >= 0) { st[sp++] = k; v = A[k].to; continue; }
                if (!sp) break;
                lev[v] = -2; v = A[st[--sp] ^ 1].to; it[v] = A[it[v]].next;
            }
            if (!there) break;
            double f = -u[g] < u[v] ? -u[g] : u[v]; for (int h = 0; h < sp; h++) if (A[st[h]].c < f) f = A[st[h]].c;
            for (int h = 0; h < sp; h++) { A[st[h]].c -= f; A[st[h] ^ 1].c += f; }
            u[g] += f; u[v] -= f;
        }
    }
    qh = qt = 0; memset(lev, -1, nv * 4);                            /* what is still reached from what gains goes */
    for (int64_t i = 0; i < nv; i++) if (LIFT_CAN(i) && u[i] < -EPS) { lev[i] = 0; q[qt++] = (int32_t)i; }
    while (qh < qt) { const int32_t i = q[qh++]; for (int32_t k = head[i]; k >= 0; k = A[k].next) if (A[k].c > EPS && lev[A[k].to] < 0) { lev[A[k].to] = 0; q[qt++] = A[k].to; } }
    for (int64_t e = 0; e < ne; e++) { const int d = n[a[e]] - n[b[e]], o = d + dir * ((lev[a[e]] == 0) - (lev[b[e]] == 0)); if (a[e] != b[e] && o != d) { was += LIFT_COST(e, d); now += LIFT_COST(e, o); } }
    for (int64_t i = 0; i < qt; i++) now += LIFT_OWN(q[i], n[q[i]] + dir) - LIFT_OWN(q[i], n[q[i]]);
    was -= now; if (was > 1e-7) for (int64_t i = 0; i < qt; i++) n[q[i]] += dir; else was = 0;
    free(u); free(head); free(A); free(lev); free(q); free(it); free(st); return was;
#undef LIFT_COST
#undef LIFT_CAN
}

API double lsw_lift_solve(int64_t nv, int64_t ne, const int32_t* a, const int32_t* b, const float* w, const int32_t* need, int64_t nb, const uint8_t* fixed, const double* high, double still, int64_t cap, int32_t* n)
{
    const int TAKE = nv < 10000 ? 600 : 40; int32_t *home = xmalloc((nv + 1) * 4); memcpy(home, n, nv * 4); int32_t *st = xmalloc((nv + 2) * 4), *it = xmalloc((2 * ne + 1) * 4), *in = xmalloc(nv * 4), *qu = xmalloc(nv * 4), *mv = xmalloc((TAKE + 1) * 4), tag = 0;
    uint8_t* wait = xmalloc(nv); int64_t head = 0, qn = 0, budget = 80 * nv + 1000; double left = 0;
    memset(st, 0, (nv + 2) * 4); memset(in, 0, nv * 4); memset(wait, 0, nv);
    for (int64_t e = 0; e < ne; e++) if (a[e] != b[e]) { st[a[e] + 2]++; st[b[e] + 2]++; }      /* one over itself: nothing to be done about it */
    for (int64_t i = 1; i < nv + 2; i++) st[i] += st[i - 1];
    for (int64_t e = 0; e < ne; e++) if (a[e] != b[e]) { it[st[a[e] + 1]++] = (int32_t)e; it[st[b[e] + 1]++] = (int32_t)e; }
    /* what each edge costs at each difference: from hi (nothing) down */
    int32_t hi = -99, lo = 99; for (int64_t k = 0; k < nb; k++) { if (need[k] > hi) hi = need[k]; if (need[k] < lo) lo = need[k]; }
    const int32_t wide = nb ? hi - lo + 2 : 1; double* tab = xmalloc(ne * wide * sizeof(double));
    for (int64_t e = 0; e < ne; e++) for (int32_t j = 0; j < wide; j++) tab[e * wide + j] = lift_cost(w + nb * e, need, nb, hi - j);
#define LIFT_COST(e, d) tab[(int64_t)(e) * wide + ((d) >= hi ? 0 : (d) <= hi - wide + 1 ? wide - 1 : hi - (d))]
#define LIFT_ASK(x) do { const int32_t y_ = (x); if (!wait[y_] && !fixed[y_]) { wait[y_] = 1; qu[(head + qn++) % nv] = y_; } } while (0)
    /* kept up to date: what moving a variable alone, one up, one down, two .., changes; what is wrong at it. What changes when others move along: fix, for the move looked at */
    static const int DIR[6] = { 1, -1, 2, -2, 3, -3 }; double *D = xmalloc((nv * 6 + 1) * sizeof(double)), *less = xmalloc((nv * 6 + 1) * sizeof(double)), *last = xmalloc((nv * 6 + 1) * sizeof(double)), *now = xmalloc((nv + 1) * sizeof(double)), *fix = xmalloc((nv + 1) * sizeof(double)), *dl = xmalloc((TAKE + 1) * sizeof(double)); int32_t* seen = xmalloc((nv + 1) * 4);
    memset(seen, 0, nv * 4); for (int64_t i = 0; i < nv; i++) { now[i] = 0; for (int g = 0; g < 6; g++) { D[i * 6 + g] = LIFT_OWN(i, n[i] + DIR[g]) - LIFT_OWN(i, n[i]); less[i * 6 + g] = 0; last[i * 6 + g] = 1e30; } }
#define LIFT_EDGE(e, d, sign) do { const int d_ = (d); if (d_ < hi + 3) { const double c_ = LIFT_COST(e, d_); const int64_t p_ = 6 * (int64_t)a[e], q_ = 6 * (int64_t)b[e]; now[a[e]] += (sign) * c_; now[b[e]] += (sign) * c_; \
        for (int g_ = 0; g_ < 6; g_++) { const double u_ = LIFT_COST(e, d_ + DIR[g_]) - c_, v_ = LIFT_COST(e, d_ - DIR[g_]) - c_; D[p_ + g_] += (sign) * u_; D[q_ + g_] += (sign) * v_; if (u_ < 0) less[p_ + g_] += (sign) * u_; if (v_ < 0) less[q_ + g_] += (sign) * v_; } } } while (0)
#define LIFT_JOIN(x_) do { const int32_t j_ = (x_); for (int32_t k_ = st[j_]; k_ < st[j_ + 1]; k_++) { \
        const int32_t e_ = it[k_], y_ = a[e_] == j_ ? b[e_] : a[e_]; const int d_ = n[a[e_]] - n[b[e_]]; if (in[y_] == tag || d_ >= hi + 3) continue; \
        if (seen[y_] != tag) { seen[y_] = tag; fix[y_] = 0; } fix[y_] += 2 * LIFT_COST(e_, d_) - LIFT_COST(e_, d_ + dir) - LIFT_COST(e_, d_ - dir); } } while (0)
    for (int64_t e = 0; e < ne; e++) if (a[e] != b[e]) { LIFT_EDGE(e, n[a[e]] - n[b[e]], 1); if (LIFT_COST(e, n[a[e]] - n[b[e]]) > 1e-6) { LIFT_ASK(a[e]); LIFT_ASK(b[e]); } }
    for (int64_t i = 0; i < nv; i++) if (n[i]) LIFT_ASK((int32_t)i);
    while (qn && budget-- > 0) {
        const int32_t i = qu[head]; head = (head + 1) % nv; qn--; wait[i] = 0; const int much = now[i] > 2e-5;       /* no more than what is wrong at it is to be gained by it */
        for (int go = much ? 0 : 1; go < (much ? 6 : 2); go++) {            /* one up, one down; two; three: where one step does not help yet */
            const int dir = DIR[go]; const int64_t me = (int64_t)i * 6 + go; const double own = less[me]; double gain = 0, best = -1e-7; int nm = 1, bestn = 0;
            if (n[i] + dir < 0 || n[i] + dir > cap) continue;
            if (D[me] >= best && (own > -2e-5 || (st[i + 1] - st[i] > 300 && D[me] > last[me] - 1e-5))) continue;      /* nothing to gain, or no more than when it was looked at before */
            last[me] = D[me];
            mv[0] = i; in[i] = ++tag; dl[0] = D[me]; if (own <= -2e-5) LIFT_JOIN(i);
            for (int h = 0; h < nm; h++) {
                const int32_t x = mv[h]; gain += dl[h]; if (gain < best) { best = gain; bestn = h + 1; }
                if ((gain > .5 && gain > 2 * now[i]) || (h > TAKE / 2 && gain > best + .02) || (!h && own > -2e-5)) break;      /* the first of them has to gain something itself */
                for (int32_t k = st[x]; k < st[x + 1] && nm < TAKE; k++) {
                    const int32_t e = it[k], y = a[e] == x ? b[e] : a[e]; const int d = n[a[e]] - n[b[e]];
                    if (in[y] == tag || fixed[y] || n[y] + dir < 0 || n[y] + dir > cap || LIFT_COST(e, d + (a[e] == x ? dir : -dir)) - LIFT_COST(e, d) <= 1e-5) continue;
                    const double g = D[(int64_t)y * 6 + go] + (seen[y] == tag ? fix[y] : 0); if (g >= 2e-3) continue;
                    in[y] = tag; dl[nm] = g; mv[nm++] = y; LIFT_JOIN(y);
                }
            }
            if (!bestn) continue;
            for (int h = 0; h < bestn; h++) {
                const int32_t x = mv[h];
                for (int32_t k = st[x]; k < st[x + 1]; k++) { const int32_t e = it[k]; const int d = n[a[e]] - n[b[e]], d2 = d + (a[e] == x ? dir : -dir); LIFT_EDGE(e, d, -1); LIFT_EDGE(e, d2, 1); }
                for (int g = 0; g < 6; g++) D[x * 6 + g] += LIFT_OWN(x, n[x] + dir + DIR[g]) - LIFT_OWN(x, n[x] + dir) - LIFT_OWN(x, n[x] + DIR[g]) + LIFT_OWN(x, n[x]);
                n[x] += dir;
            }
            for (int h = 0; h < bestn; h++) { LIFT_ASK(mv[h]); for (int32_t k = st[mv[h]]; k < st[mv[h] + 1]; k++) LIFT_ASK(a[it[k]] == mv[h] ? b[it[k]] : a[it[k]]); }
            break;
        }
    }
    free(D); free(less); free(last); free(now); free(fix); free(dl); free(seen);
#undef LIFT_EDGE
#undef LIFT_JOIN
    for (int go = 0, idle = 0; go < 60 && idle < 4; go++) { const double g = lift_jump(nv, ne, a, b, tab, hi, wide, fixed, high, still, home, cap, n, DIR[go % 4]); idle = g > 2e-4 ? 0 : idle + 1; }      /* and all that is to be gained together */
    for (int64_t e = 0; e < ne; e++) left += LIFT_COST(e, n[a[e]] - n[b[e]]);
#undef LIFT_COST
#undef LIFT_ASK
    free(st); free(it); free(in); free(qu); free(mv); free(wait); free(tab); free(home); return left;
}

/* ---------------------------------------------------------------- H.264 encoder for the PSP's movies (pmf.py)
 * 480x272, main profile, level 2.1, as LSW2's own movies are: whole pictures and pictures predicted from the one before, one reference,
 * arithmetic coding. Whole numbers only, so the movie is the same on every system. */
/* Constants of ITU-T H.264: context starts m, n (tables 9-12 to 9-33, contexts 0 to 459; for P slices cabac_init_idc 0),
 * the range of the less probable symbol (table 9-44) and the state after it (table 9-45). */
static const int8_t v_ctx_i[460][2] = {
	{20,-15},{2,54},{3,74},{20,-15},{2,54},{3,74},{-28,127},{-23,104},{-6,53},{-1,54},{7,51},{0,0},
	{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},
	{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},
	{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},
	{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},{0,0},
	{0,41},{0,63},{0,63},{0,63},{-9,83},{4,86},{0,97},{-7,72},{13,41},{3,62},{0,11},{1,55},
	{0,69},{-17,127},{-13,102},{0,82},{-7,74},{-21,107},{-27,127},{-31,127},{-24,127},{-18,95},{-27,127},{-21,114},
	{-30,127},{-17,123},{-12,115},{-16,122},{-11,115},{-12,63},{-2,68},{-15,84},{-13,104},{-3,70},{-8,93},{-10,90},
	{-30,127},{-1,74},{-6,97},{-7,91},{-20,127},{-4,56},{-5,82},{-7,76},{-22,125},{-7,93},{-11,87},{-3,77},
	{-5,71},{-4,63},{-4,68},{-12,84},{-7,62},{-7,65},{8,61},{5,56},{-2,66},{1,64},{0,61},{-2,78},
	{1,50},{7,52},{10,35},{0,44},{11,38},{1,45},{0,46},{5,44},{31,17},{1,51},{7,50},{28,19},
	{16,33},{14,62},{-13,108},{-15,100},{-13,101},{-13,91},{-12,94},{-10,88},{-16,84},{-10,86},{-7,83},{-13,87},
	{-19,94},{1,70},{0,72},{-5,74},{18,59},{-8,102},{-15,100},{0,95},{-4,75},{2,72},{-11,75},{-3,71},
	{15,46},{-13,69},{0,62},{0,65},{21,37},{-15,72},{9,57},{16,54},{0,62},{12,72},{24,0},{15,9},
	{8,25},{13,18},{15,9},{13,19},{10,37},{12,18},{6,29},{20,33},{15,30},{4,45},{1,58},{0,62},
	{7,61},{12,38},{11,45},{15,39},{11,42},{13,44},{16,45},{12,41},{10,49},{30,34},{18,42},{10,55},
	{17,51},{17,46},{0,89},{26,-19},{22,-17},{26,-17},{30,-25},{28,-20},{33,-23},{37,-27},{33,-23},{40,-28},
	{38,-17},{33,-11},{40,-15},{41,-6},{38,1},{41,17},{30,-6},{27,3},{26,22},{37,-16},{35,-4},{38,-8},
	{38,-3},{37,3},{38,5},{42,0},{35,16},{39,22},{14,48},{27,37},{21,60},{12,68},{2,97},{-3,71},
	{-6,42},{-5,50},{-3,54},{-2,62},{0,58},{1,63},{-2,72},{-1,74},{-9,91},{-5,67},{-5,27},{-3,39},
	{-2,44},{0,46},{-16,64},{-8,68},{-10,78},{-6,77},{-10,86},{-12,92},{-15,55},{-10,60},{-6,62},{-4,65},
	{-12,73},{-8,76},{-7,80},{-9,88},{-17,110},{-11,97},{-20,84},{-11,79},{-6,73},{-4,74},{-13,86},{-13,96},
	{-11,97},{-19,117},{-8,78},{-5,33},{-4,48},{-2,53},{-3,62},{-13,71},{-10,79},{-12,86},{-13,90},{-14,97},
	{0,0},{-6,93},{-6,84},{-8,79},{0,66},{-1,71},{0,62},{-2,60},{-2,59},{-5,75},{-3,62},{-4,58},
	{-9,66},{-1,79},{0,71},{3,68},{10,44},{-7,62},{15,36},{14,40},{16,27},{12,29},{1,44},{20,36},
	{18,32},{5,42},{1,48},{10,62},{17,46},{9,64},{-12,104},{-11,97},{-16,96},{-7,88},{-8,85},{-7,85},
	{-9,85},{-13,88},{4,66},{-3,77},{-3,76},{-6,76},{10,58},{-1,76},{-1,83},{-7,99},{-14,95},{2,95},
	{0,76},{-5,74},{0,70},{-11,75},{1,68},{0,65},{-14,73},{3,62},{4,62},{-1,68},{-13,75},{11,55},
	{5,64},{12,70},{15,6},{6,19},{7,16},{12,14},{18,13},{13,11},{13,15},{15,16},{12,23},{13,23},
	{15,20},{14,26},{14,44},{17,40},{17,47},{24,17},{21,21},{25,22},{31,27},{22,29},{19,35},{14,50},
	{10,57},{7,63},{-2,77},{-4,82},{-3,94},{9,69},{-12,109},{36,-35},{36,-34},{32,-26},{37,-30},{44,-32},
	{34,-18},{34,-15},{40,-15},{33,-7},{35,-5},{33,0},{38,2},{33,13},{23,35},{13,58},{29,-3},{26,0},
	{22,30},{31,-7},{35,-15},{34,-3},{34,3},{36,-1},{34,5},{32,11},{35,5},{34,12},{39,11},{30,29},
	{34,26},{29,39},{19,66},{31,21},{31,31},{25,50},{-17,120},{-20,112},{-18,114},{-11,85},{-15,92},{-14,89},
	{-26,71},{-15,81},{-14,80},{0,68},{-14,70},{-24,56},{-23,68},{-24,50},{-11,74},{23,-13},{26,-13},{40,-15},
	{49,-14},{44,3},{45,6},{44,34},{33,54},{19,82},{-3,75},{-1,23},{1,34},{1,43},{0,54},{-2,55},
	{0,61},{1,64},{0,68},{-9,92},{-14,106},{-13,97},{-15,90},{-12,90},{-18,88},{-10,73},{-9,79},{-14,86},
	{-10,73},{-10,70},{-10,69},{-5,66},{-9,64},{-5,58},{2,59},{21,-10},{24,-11},{28,-8},{28,-1},{29,3},
	{29,9},{35,20},{29,36},{14,67},
};
static const int8_t v_ctx_p[460][2] = {
	{20,-15},{2,54},{3,74},{20,-15},{2,54},{3,74},{-28,127},{-23,104},{-6,53},{-1,54},{7,51},{23,33},
	{23,2},{21,0},{1,9},{0,49},{-37,118},{5,57},{-13,78},{-11,65},{1,62},{12,49},{-4,73},{17,50},
	{18,64},{9,43},{29,0},{26,67},{16,90},{9,104},{-46,127},{-20,104},{1,67},{-13,78},{-11,65},{1,62},
	{-6,86},{-17,95},{-6,61},{9,45},{-3,69},{-6,81},{-11,96},{6,55},{7,67},{-5,86},{2,88},{0,58},
	{-3,76},{-10,94},{5,54},{4,69},{-3,81},{0,88},{-7,67},{-5,74},{-4,74},{-5,80},{-7,72},{1,58},
	{0,41},{0,63},{0,63},{0,63},{-9,83},{4,86},{0,97},{-7,72},{13,41},{3,62},{0,45},{-4,78},
	{-3,96},{-27,126},{-28,98},{-25,101},{-23,67},{-28,82},{-20,94},{-16,83},{-22,110},{-21,91},{-18,102},{-13,93},
	{-29,127},{-7,92},{-5,89},{-7,96},{-13,108},{-3,46},{-1,65},{-1,57},{-9,93},{-3,74},{-9,92},{-8,87},
	{-23,126},{5,54},{6,60},{6,59},{6,69},{-1,48},{0,68},{-4,69},{-8,88},{-2,85},{-6,78},{-1,75},
	{-7,77},{2,54},{5,50},{-3,68},{1,50},{6,42},{-4,81},{1,63},{-4,70},{0,67},{2,57},{-2,76},
	{11,35},{4,64},{1,61},{11,35},{18,25},{12,24},{13,29},{13,36},{-10,93},{-7,73},{-2,73},{13,46},
	{9,49},{-7,100},{9,53},{2,53},{5,53},{-2,61},{0,56},{0,56},{-13,63},{-5,60},{-1,62},{4,57},
	{-6,69},{4,57},{14,39},{4,51},{13,68},{3,64},{1,61},{9,63},{7,50},{16,39},{5,44},{4,52},
	{11,48},{-5,60},{-1,59},{0,59},{22,33},{5,44},{14,43},{-1,78},{0,60},{9,69},{11,28},{2,40},
	{3,44},{0,49},{0,46},{2,44},{2,51},{0,47},{4,39},{2,62},{6,46},{0,54},{3,54},{2,58},
	{4,63},{6,51},{6,57},{7,53},{6,52},{6,55},{11,45},{14,36},{8,53},{-1,82},{7,55},{-3,78},
	{15,46},{22,31},{-1,84},{25,7},{30,-7},{28,3},{28,4},{32,0},{34,-1},{30,6},{30,6},{32,9},
	{31,19},{26,27},{26,30},{37,20},{28,34},{17,70},{1,67},{5,59},{9,67},{16,30},{18,32},{18,35},
	{22,29},{24,31},{23,38},{18,43},{20,41},{11,63},{9,59},{9,64},{-1,94},{-2,89},{-9,108},{-6,76},
	{-2,44},{0,45},{0,52},{-3,64},{-2,59},{-4,70},{-4,75},{-8,82},{-17,102},{-9,77},{3,24},{0,42},
	{0,48},{0,55},{-6,59},{-7,71},{-12,83},{-11,87},{-30,119},{1,58},{-3,29},{-1,36},{1,38},{2,43},
	{-6,55},{0,58},{0,64},{-3,74},{-10,90},{0,70},{-4,29},{5,31},{7,42},{1,59},{-2,58},{-3,72},
	{-3,81},{-11,97},{0,58},{8,5},{10,14},{14,18},{13,27},{2,40},{0,58},{-3,70},{-6,79},{-8,85},
	{0,0},{-13,106},{-16,106},{-10,87},{-21,114},{-18,110},{-14,98},{-22,110},{-21,106},{-18,103},{-21,107},{-23,108},
	{-26,112},{-10,96},{-12,95},{-5,91},{-9,93},{-22,94},{-5,86},{9,67},{-4,80},{-10,85},{-1,70},{7,60},
	{9,58},{5,61},{12,50},{15,50},{18,49},{17,54},{10,41},{7,46},{-1,51},{7,49},{8,52},{9,41},
	{6,47},{2,55},{13,41},{10,44},{6,50},{5,53},{13,49},{4,63},{6,64},{-2,69},{-2,59},{6,70},
	{10,44},{9,31},{12,43},{3,53},{14,34},{10,38},{-3,52},{13,40},{17,32},{7,44},{7,38},{13,50},
	{10,57},{26,43},{14,11},{11,14},{9,11},{18,11},{21,9},{23,-2},{32,-15},{32,-15},{34,-21},{39,-23},
	{42,-33},{41,-31},{46,-28},{38,-12},{21,29},{45,-24},{53,-45},{48,-26},{65,-43},{43,-19},{39,-10},{30,9},
	{18,26},{20,27},{0,57},{-14,82},{-5,75},{-19,97},{-35,125},{27,0},{28,0},{31,-4},{27,6},{34,8},
	{30,10},{24,22},{33,19},{22,32},{26,31},{21,41},{26,44},{23,47},{16,65},{14,71},{8,60},{6,63},
	{17,65},{21,24},{23,20},{26,23},{27,32},{28,23},{28,24},{23,40},{24,32},{28,29},{23,42},{19,57},
	{22,53},{22,61},{11,86},{12,40},{11,51},{14,59},{-4,79},{-7,71},{-5,69},{-9,70},{-8,66},{-10,68},
	{-19,73},{-12,69},{-16,70},{-15,67},{-20,62},{-19,70},{-16,66},{-22,65},{-20,63},{9,-2},{26,-9},{33,-9},
	{39,-7},{41,-2},{45,3},{49,9},{45,27},{36,59},{-6,66},{-7,35},{-7,42},{-8,45},{-5,48},{-12,56},
	{-6,60},{-5,62},{-8,66},{-8,76},{-5,85},{-6,81},{-10,77},{-7,81},{-17,80},{-18,73},{-4,74},{-10,83},
	{-9,71},{-9,67},{-1,61},{-8,66},{-14,66},{0,59},{2,59},{21,-13},{33,-14},{39,-7},{46,-2},{51,2},
	{60,6},{61,17},{55,34},{42,62},
};
static const uint8_t v_lps[64][4] = {
	{128,176,208,240},{128,167,197,227},{128,158,187,216},{123,150,178,205},{116,142,169,195},{111,135,160,185},{105,128,152,175},{100,122,144,166},
	{95,116,137,158},{90,110,130,150},{85,104,123,142},{81,99,117,135},{77,94,111,128},{73,89,105,122},{69,85,100,116},{66,80,95,110},
	{62,76,90,104},{59,72,86,99},{56,69,81,94},{53,65,77,89},{51,62,73,85},{48,59,69,80},{46,56,66,76},{43,53,63,72},
	{41,50,59,69},{39,48,56,65},{37,45,54,62},{35,43,51,59},{33,41,48,56},{32,39,46,53},{30,37,43,50},{29,35,41,48},
	{27,33,39,45},{26,31,37,43},{24,30,35,41},{23,28,33,39},{22,27,32,37},{21,26,30,35},{20,24,29,33},{19,23,27,31},
	{18,22,26,30},{17,21,25,28},{16,20,23,27},{15,19,22,25},{14,18,21,24},{14,17,20,23},{13,16,19,22},{12,15,18,21},
	{12,14,17,20},{11,14,16,19},{11,13,15,18},{10,12,15,17},{10,12,14,16},{9,11,13,15},{9,11,12,14},{8,10,12,14},
	{8,9,11,13},{7,9,11,12},{7,9,10,12},{7,8,10,11},{6,8,9,11},{6,7,9,10},{6,7,8,9},{2,2,2,2},
};
static const uint8_t v_next_lps[64] = {
	0,0,1,2,2,4,4,5,6,7,8,9,9,11,11,12,13,13,15,15,16,16,18,18,19,19,21,21,22,22,23,24,
	24,25,26,26,27,27,28,29,29,30,30,30,31,32,32,33,33,33,34,34,35,35,35,36,36,36,37,37,37,38,38,63,
};
#define VW 480
#define VH 272
#define VMW (VW / 16)
#define VMH (VH / 16)
#define VPAD 48
#define VST (VW + 2 * VPAD)
#define VRH (VH + 2 * VPAD)

typedef struct {
	uint8_t* b; int64_t n, cap;             /* written bytes (kept counting past cap) */
	uint32_t low, range; int outstanding, first, acc, nacc, zeros;
	uint8_t st[460];                        /* pStateIdx << 1 | valMPS */
} vbits;

typedef struct {
	uint8_t skip, intra, i4, cbp, cmode;    /* cbp: luma 4 bits | chroma << 4 */
	uint8_t i16, i16m, p8;
	int8_t m4[16];                          /* intra 4x4 modes, raster */
	int16_t mv[4][2];
	uint8_t nz[16], nzc[2][4], dc, dcc;     /* coded_block_flag of each block; raster */
	uint8_t mvdx[4], mvdy[4];               /* |mvd|, at most 255 */
} vmb;

typedef struct {
	int qp, qpc, lambda, idr, frame_num, idr_id;
	const uint8_t* src[3];
	uint8_t *rec[3], *ref[3], *hb, *hh, *hj; /* origin of the padded planes; half-pel planes of ref */
	uint8_t* mem[9];
	vmb mb[VMW * VMH], old[VMW * VMH];
	vbits o;
} venc;

static int v_clip(int x) { return x < 0 ? 0 : x > 255 ? 255 : x; }
static int v_abs(int x) { return x < 0 ? -x : x; }
static int v_med(int a, int b, int c) { int lo = a < b ? a : b, hi = a < b ? b : a; return c < lo ? lo : c > hi ? hi : c; }

/* ---- bits: bytes go out with the 3 that keeps 00 00 01 from appearing inside a unit */
static void v_raw(vbits* o, int x) { if (o->n < o->cap) o->b[o->n] = (uint8_t)x; o->n++; }
static void v_byte(vbits* o, int x)
{
	if (o->zeros >= 2 && x <= 3) { v_raw(o, 3); o->zeros = 0; }
	v_raw(o, x); o->zeros = x ? 0 : o->zeros + 1;
}
static void v_bit(vbits* o, int x) { o->acc = o->acc << 1 | x; if (++o->nacc == 8) { v_byte(o, o->acc & 255); o->acc = o->nacc = 0; } }
static void v_u(vbits* o, uint32_t x, int n) { while (n--) v_bit(o, x >> n & 1); }
static void v_ue(vbits* o, uint32_t x) { int n = 0; x++; while (x >> (n + 1)) n++; v_u(o, 0, n); v_u(o, x, n + 1); }
static void v_se(vbits* o, int x) { v_ue(o, x > 0 ? 2 * x - 1 : -2 * x); }
static void v_unit(vbits* o, int head) { v_raw(o, 0); v_raw(o, 0); v_raw(o, 0); v_raw(o, 1); v_raw(o, head); o->zeros = o->acc = o->nacc = 0; }
static void v_end(vbits* o) { v_bit(o, 1); while (o->nacc) v_bit(o, 0); }

/* ---- arithmetic coder (9.3.4.2) */
static void v_put(vbits* o, int x)
{
	if (o->first) o->first = 0; else v_bit(o, x);
	while (o->outstanding) { v_bit(o, !x); o->outstanding--; }
}
static void v_renorm(vbits* o)
{
	while (o->range < 256) {
		if (o->low < 256) v_put(o, 0);
		else if (o->low >= 512) { o->low -= 512; v_put(o, 1); }
		else { o->low -= 256; o->outstanding++; }
		o->range <<= 1; o->low <<= 1;
	}
}
static void v_enc(vbits* o, int ctx, int x)
{
	int s = o->st[ctx] >> 1, mps = o->st[ctx] & 1; uint32_t l = v_lps[s][o->range >> 6 & 3];
	o->range -= l;
	if (x != mps) { o->low += o->range; o->range = l; if (!s) mps ^= 1; s = v_next_lps[s]; }
	else if (s < 62) s++;
	o->st[ctx] = (uint8_t)(s << 1 | mps); v_renorm(o);
}
static void v_byp(vbits* o, int x)
{
	o->low <<= 1; if (x) o->low += o->range;
	if (o->low >= 1024) { v_put(o, 1); o->low -= 1024; } else if (o->low < 512) v_put(o, 0); else { o->low -= 512; o->outstanding++; }
}
static void v_term(vbits* o, int x)
{
	o->range -= 2;
	if (!x) { v_renorm(o); return; }
	o->low += o->range; o->range = 2; v_renorm(o);
	v_put(o, o->low >> 9 & 1); v_u(o, (o->low >> 7 & 3) | 1, 2);          /* the last bit is the unit's stop bit */
}
static void v_start(vbits* o, int qp, int p)
{
	int i;
	for (i = 0; i < 460; i++) {
		const int8_t* t = p ? v_ctx_p[i] : v_ctx_i[i]; int s = ((t[0] * qp) >> 4) + t[1];
		s = s < 1 ? 1 : s > 126 ? 126 : s; o->st[i] = (uint8_t)(s <= 63 ? (63 - s) << 1 : (s - 64) << 1 | 1);
	}
	o->low = 0; o->range = 510; o->first = 1; o->outstanding = 0;
}
static void v_expgolomb(vbits* o, int x, int k)
{
	while (x >= 1 << k) { v_byp(o, 1); x -= 1 << k; k++; }
	v_byp(o, 0); while (k--) v_byp(o, x >> k & 1);
}

/* ---- transform and quantisation */
static const uint8_t v_zig[16] = { 0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15 };
static const int v_mf[6][3] = { {13107,5243,8066}, {11916,4660,7490}, {10082,4194,6554}, {9362,3647,5825}, {8192,3355,5243}, {7282,2893,4559} };
static const int v_v[6][3] = { {10,16,13}, {11,18,14}, {13,20,16}, {14,23,18}, {16,25,20}, {18,29,23} };
static const uint8_t v_qpc[52] = { 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,29,30,31,32,32,33,34,34,35,35,
	36,36,37,37,37,38,38,38,39,39,39,39 };
#define VPOS(i) (((i) & 1) && ((i) >> 2 & 1) ? 1 : ((i) & 1) || ((i) >> 2 & 1) ? 2 : 0)

static void v_fdct(int* c, const uint8_t* s, int ss, const uint8_t* p, int ps)
{
	int i, d[16];
	for (i = 0; i < 16; i++) d[i] = s[(i >> 2) * ss + (i & 3)] - p[(i >> 2) * ps + (i & 3)];
	for (i = 0; i < 4; i++) {
		int *x = d + 4 * i, a = x[0] + x[3], b = x[1] + x[2], e = x[1] - x[2], f = x[0] - x[3];
		x[0] = a + b; x[1] = 2 * f + e; x[2] = a - b; x[3] = f - 2 * e;
	}
	for (i = 0; i < 4; i++) {
		int a = d[i] + d[12 + i], b = d[4 + i] + d[8 + i], e = d[4 + i] - d[8 + i], f = d[i] - d[12 + i];
		c[i] = a + b; c[4 + i] = 2 * f + e; c[8 + i] = a - b; c[12 + i] = f - 2 * e;
	}
}
static void v_idct(const int* in, uint8_t* r, int rs, const uint8_t* p, int ps)
{
	int i, c[16];
	for (i = 0; i < 4; i++) {
		const int* x = in + 4 * i; int a = x[0] + x[2], b = x[0] - x[2], e = (x[1] >> 1) - x[3], f = x[1] + (x[3] >> 1);
		c[4 * i] = a + f; c[4 * i + 1] = b + e; c[4 * i + 2] = b - e; c[4 * i + 3] = a - f;
	}
	for (i = 0; i < 4; i++) {
		int a = c[i] + c[8 + i], b = c[i] - c[8 + i], e = (c[4 + i] >> 1) - c[12 + i], f = c[4 + i] + (c[12 + i] >> 1);
		r[i] = (uint8_t)v_clip(p[i] + ((a + f + 32) >> 6)); r[rs + i] = (uint8_t)v_clip(p[ps + i] + ((b + e + 32) >> 6));
		r[2 * rs + i] = (uint8_t)v_clip(p[2 * ps + i] + ((b - e + 32) >> 6)); r[3 * rs + i] = (uint8_t)v_clip(p[3 * ps + i] + ((a - f + 32) >> 6));
	}
}
/* levels l (raster) of coefficients c, from position `from` on; returns whether any is not 0 */
static int v_quant(const int* c, int* l, int qp, int intra, int from)
{
	int i, any = 0, sh = 15 + qp / 6, f = (1 << sh) / (intra ? 3 : 6);
	for (i = 0; i < 16; i++) {
		if (i < from) { l[i] = 0; continue; }
		l[i] = (v_abs(c[i]) * v_mf[qp % 6][VPOS(i)] + f) >> sh; if (c[i] < 0) l[i] = -l[i];
		any |= l[i];
	}
	return any != 0;
}
static void v_dequant(const int* l, int* c, int qp, int from) { int i; for (i = from; i < 16; i++) c[i] = l[i] * v_v[qp % 6][VPOS(i)] * (1 << qp / 6); }
static void v_had4(int* d)
{
	int i, k;
	for (k = 0; k < 2; k++) for (i = 0; i < 4; i++) {
		int *x = k ? d + i : d + 4 * i, s = k ? 4 : 1, a = x[0] + x[3 * s], b = x[s] + x[2 * s], e = x[s] - x[2 * s], f = x[0] - x[3 * s];
		x[0] = a + b; x[s] = f + e; x[2 * s] = a - b; x[3 * s] = f - e;
	}
}

/* ---- residual (7.3.5.3.3): l in coding order, n of them, category cat; the coded_block_flag has been written */
static void v_resid(vbits* o, const int* l, int n, int cat)
{
	static const uint8_t so[5] = { 0, 15, 29, 44, 47 }, ao[5] = { 0, 10, 20, 30, 39 };
	int i, last = n - 1, one = 0, gt = 0;
	while (!l[last]) last--;
	for (i = 0; i < n - 1; i++) {
		int k = cat == 3 ? (i < 2 ? i : 2) : i;
		v_enc(o, 105 + so[cat] + k, l[i] != 0);
		if (l[i]) { v_enc(o, 166 + so[cat] + k, i == last); if (i == last) break; }
	}
	for (i = last; i >= 0; i--) if (l[i]) {
		int a = v_abs(l[i]) - 1, k, c = 227 + ao[cat], m = 4 - (cat == 3);
		v_enc(o, c + (gt ? 0 : one < 3 ? one + 1 : 4), a > 0);
		if (a > 0) {
			for (k = 1; k < 14; k++) { v_enc(o, c + 5 + (gt < m ? gt : m), a > k); if (a <= k) break; }
			if (a >= 14) v_expgolomb(o, a - 14, 0);
			gt++;
		} else one++;
		v_byp(o, l[i] < 0);
	}
}

/* ---- pictures: border, half-pel planes, one predicted block */
static void v_border(uint8_t* p, int w, int h, int pad, int st)
{
	int y;
	for (y = 0; y < h; y++) { memset(p + y * st - pad, p[y * st], pad); memset(p + y * st + w, p[y * st + w - 1], pad); }
	for (y = 1; y <= pad; y++) { memcpy(p - pad - y * st, p - pad, st); memcpy(p - pad + (h - 1 + y) * st, p - pad + (h - 1) * st, st); }
}
#define V6(p, s) ((p)[-2 * (s)] - 5 * (p)[-(s)] + 20 * (p)[0] + 20 * (p)[s] - 5 * (p)[2 * (s)] + (p)[3 * (s)])
static void v_halves(venc* e)
{
	int t[VST], x, y; const int m = 4;
	for (y = -VPAD + m; y < VH + VPAD - m; y++) {
		const uint8_t* p = e->ref[0] + y * VST; uint8_t *b = e->hb + y * VST, *h = e->hh + y * VST, *j = e->hj + y * VST;
		for (x = -VPAD + m; x < VW + VPAD - m; x++) { b[x] = (uint8_t)v_clip((V6(p + x, 1) + 16) >> 5); h[x] = (uint8_t)v_clip((V6(p + x, VST) + 16) >> 5); }
		for (x = -VPAD; x < VW + VPAD; x++) t[x + VPAD] = V6(p + x, VST);
		for (x = -VPAD + m; x < VW + VPAD - m; x++) j[x] = (uint8_t)v_clip((V6(t + (x + VPAD), 1) + 512) >> 10);
	}
}
static void v_pred(const venc* e, int x, int y, int n, int mx, int my, uint8_t* d, int ds)      /* luma, n x n, quarter pixels (8.4.2.2.1) */
{
	int o = (y + (my >> 2)) * VST + x + (mx >> 2), i, k; const uint8_t *G = e->ref[0] + o, *b = e->hb + o, *h = e->hh + o, *j = e->hj + o, *p, *q = 0;
	switch ((my & 3) << 2 | (mx & 3)) {
	case 0: p = G; break;            case 1: p = G; q = b; break;       case 2: p = b; break;            case 3: p = b; q = G + 1; break;
	case 4: p = G; q = h; break;     case 5: p = b; q = h; break;       case 6: p = b; q = j; break;     case 7: p = b; q = h + 1; break;
	case 8: p = h; break;            case 9: p = h; q = j; break;       case 10: p = j; break;           case 11: p = j; q = h + 1; break;
	case 12: p = h; q = G + VST; break; case 13: p = h; q = b + VST; break; case 14: p = j; q = b + VST; break; default: p = h + 1; q = b + VST;
	}
	for (i = 0; i < n; i++, d += ds, p += VST) {
		if (q) { for (k = 0; k < n; k++) d[k] = (uint8_t)((p[k] + q[k] + 1) >> 1); q += VST; } else memcpy(d, p, n);
	}
}
static void v_predc(const venc* e, int c, int x, int y, int n, int mx, int my, uint8_t* d, int ds)
{
	const uint8_t* p = e->ref[c] + (y + (my >> 3)) * (VST / 2) + x + (mx >> 3); int i, k, fx = mx & 7, fy = my & 7, s = VST / 2;
	for (i = 0; i < n; i++, p += s, d += ds)
		for (k = 0; k < n; k++) d[k] = (uint8_t)(((8 - fx) * (8 - fy) * p[k] + fx * (8 - fy) * p[k + 1] + (8 - fx) * fy * p[k + s] + fx * fy * p[k + s + 1] + 32) >> 6);
}

/* ---- costs */
static int v_sad(const uint8_t* a, int as, const uint8_t* b, int bs, int n)
{
	int i, k, s = 0;
	for (i = 0; i < n; i++, a += as, b += bs) for (k = 0; k < n; k++) s += v_abs(a[k] - b[k]);
	return s;
}
static int v_satd(const uint8_t* a, int as, const uint8_t* b, int bs, int n)
{
	int x, y, i, s = 0, d[16];
	for (y = 0; y < n; y += 4) for (x = 0; x < n; x += 4) {
		for (i = 0; i < 16; i++) d[i] = a[(y + (i >> 2)) * as + x + (i & 3)] - b[(y + (i >> 2)) * bs + x + (i & 3)];
		v_had4(d); for (i = 0; i < 16; i++) s += v_abs(d[i]);
	}
	return s >> 1;
}
static int v_mvbits(int d) { int n = 1; d = v_abs(d); while (d) { n += 2; d >>= 1; } return n; }

/* ---- motion: neighbours and prediction (8.4.1.3). Blocks are the four 8x8 of a macroblock */
static const vmb* v_mbat(const venc* e, int mx, int my, int cx, int cy)
{
	if (mx < 0 || my < 0 || mx >= VMW || my > cy || (my == cy && mx > cx)) return 0;
	return &e->mb[my * VMW + mx];
}
static int v_mvat(const venc* e, int cx, int cy, int bx, int by, int cur, int* v)      /* 8x8 block at bx, by of the picture: -1 not there, 0 intra, 1 mv */
{
	const vmb* m; int k = (by & 1) << 1 | (bx & 1);
	if (bx < 0 || by < 0) return -1;
	m = v_mbat(e, bx >> 1, by >> 1, cx, cy); v[0] = v[1] = 0;
	if (!m || (bx >> 1 == cx && by >> 1 == cy && k >= cur)) return -1;
	if (m->intra) return 0;
	v[0] = m->mv[k][0]; v[1] = m->mv[k][1]; return 1;
}
static void v_mvp(const venc* e, int cx, int cy, int cur, int w, int* p)               /* cur: 0..3, w: its width in 8x8 blocks */
{
	int bx = cx * 2 + (cur & 1), by = cy * 2 + (cur >> 1), a[2], b[2], c[2], A, B, C;
	A = v_mvat(e, cx, cy, bx - 1, by, cur, a); B = v_mvat(e, cx, cy, bx, by - 1, cur, b); C = v_mvat(e, cx, cy, bx + w, by - 1, cur, c);
	if (C < 0) C = v_mvat(e, cx, cy, bx - 1, by - 1, cur, c);
	if (A < 0) a[0] = a[1] = 0;
	if (B < 0) b[0] = b[1] = 0;
	if (C < 0) c[0] = c[1] = 0;
	if (B < 0 && C < 0 && A >= 0) { p[0] = a[0]; p[1] = a[1]; }
	else if ((A == 1) + (B == 1) + (C == 1) == 1) { const int* q = A == 1 ? a : B == 1 ? b : c; p[0] = q[0]; p[1] = q[1]; }
	else { p[0] = v_med(a[0], b[0], c[0]); p[1] = v_med(a[1], b[1], c[1]); }
}
static void v_skipmv(const venc* e, int cx, int cy, int* p)
{
	int a[2], b[2], A = v_mvat(e, cx, cy, cx * 2 - 1, cy * 2, 0, a), B = v_mvat(e, cx, cy, cx * 2, cy * 2 - 1, 0, b);
	if (A < 0 || B < 0 || (A == 1 && !a[0] && !a[1]) || (B == 1 && !b[0] && !b[1])) { p[0] = p[1] = 0; return; }
	v_mvp(e, cx, cy, 0, 2, p);
}
static int v_search(const venc* e, int x, int y, int n, const int* p, const int (*cand)[2], int nc, int* mv)
{
	const uint8_t* s = e->src[0] + y * VW + x; uint8_t t[256]; int i, k, best = 1 << 30, bx = 0, by = 0, step, lam = e->lambda;
	const int x0 = -x - 24, x1 = VW - n - x + 24, y0 = -y - 24, y1 = VH - n - y + 24;
#define VTRY(X, Y) do { int X_ = (X), Y_ = (Y); if (X_ >= x0 && X_ <= x1 && Y_ >= y0 && Y_ <= y1) { \
		int c_ = v_sad(s, VW, e->ref[0] + (y + Y_) * VST + x + X_, VST, n) + lam * (v_mvbits(4 * X_ - p[0]) + v_mvbits(4 * Y_ - p[1])); \
		if (c_ < best) { best = c_; bx = X_; by = Y_; } } } while (0)
	VTRY(0, 0); VTRY((p[0] + 2) >> 2, (p[1] + 2) >> 2);
	for (i = 0; i < nc; i++) VTRY((cand[i][0] + 2) >> 2, (cand[i][1] + 2) >> 2);
	if (n == 16 && best > 256 * 6) { int gx, gy; for (gy = -24; gy <= 24; gy += 4) for (gx = -32; gx <= 32; gx += 4) VTRY(gx, gy); }
	for (step = 4; step; step >>= 1) for (k = 0; k < 16; k++) {
		int ox = bx, oy = by;
		VTRY(ox - step, oy); VTRY(ox + step, oy); VTRY(ox, oy - step); VTRY(ox, oy + step);
		VTRY(ox - step, oy - step); VTRY(ox + step, oy - step); VTRY(ox - step, oy + step); VTRY(ox + step, oy + step);
		if (ox == bx && oy == by) break;
	}
#undef VTRY
	mv[0] = 4 * bx; mv[1] = 4 * by; best = 1 << 30;
	for (step = 2; step; step--) {
		int ox = mv[0], oy = mv[1];
		for (i = 0; i < 9; i++) {
			int X = ox + step * (i == 0 ? 0 : (i - 1) % 3 - 1), Y = oy + step * (i == 0 ? 0 : (i - 1) / 3 - 1), c;
			if (i == 5 || X < 4 * x0 || X > 4 * x1 || Y < 4 * y0 || Y > 4 * y1) continue;
			v_pred(e, x, y, n, X, Y, t, 16); c = v_satd(s, VW, t, 16, n) + lam * (v_mvbits(X - p[0]) + v_mvbits(Y - p[1]));
			if (c < best) { best = c; mv[0] = X; mv[1] = Y; }
		}
	}
	return best;
}

/* ---- intra prediction */
static void v_i16(const uint8_t* r, int st, int n, int mode, int L, int T, uint8_t* d)      /* n 16: modes V H DC plane; 8: DC H V plane mapped to the same by the caller */
{
	int i, k;
	if (mode == 0) for (i = 0; i < n; i++) memcpy(d + 16 * i, r - st, n);
	else if (mode == 1) for (i = 0; i < n; i++) memset(d + 16 * i, r[i * st - 1], n);
	else if (mode == 2) {
		int s = 0; const int lg = n == 16 ? 4 : 2;
		if (n == 16) {
			for (i = 0; i < n; i++) s += (L ? r[i * st - 1] : 0) + (T ? r[i - st] : 0);
			s = L && T ? (s + 16) >> 5 : L || T ? (s + 8) >> 4 : 128;
			for (i = 0; i < n; i++) memset(d + 16 * i, s, n);
		} else for (k = 0; k < 4; k++) {                                          /* each 4x4 of chroma has its own mean */
			int x = (k & 1) * 4, y = (k >> 1) * 4, a = 0, b = 0;
			for (i = 0; i < 4; i++) { if (T) a += r[x + i - st]; if (L) b += r[(y + i) * st - 1]; }
			if (k == 1 && T) s = (a + 2) >> lg; else if (k == 2 && L) s = (b + 2) >> lg;
			else s = L && T ? (a + b + 4) >> 3 : T ? (a + 2) >> lg : L ? (b + 2) >> lg : 128;
			for (i = 0; i < 4; i++) memset(d + 16 * (y + i) + x, s, 4);
		}
	} else {
		int h = 0, v = 0, m = n / 2, a, b, c;
		for (i = 1; i <= m; i++) { h += i * (r[m - 1 + i - st] - r[m - 1 - i - st]); v += i * (r[(m - 1 + i) * st - 1] - r[(m - 1 - i) * st - 1]); }
		b = n == 16 ? (5 * h + 32) >> 6 : (34 * h + 32) >> 6; c = n == 16 ? (5 * v + 32) >> 6 : (34 * v + 32) >> 6;
		a = 16 * (r[(n - 1) * st - 1] + r[n - 1 - st]);
		for (i = 0; i < n; i++) for (k = 0; k < n; k++) d[16 * i + k] = (uint8_t)v_clip((a + b * (k - m + 1) + c * (i - m + 1) + 16) >> 5);
	}
}
#define V3(a, b, c) (uint8_t)(((a) + 2 * (b) + (c) + 2) >> 2)
#define V2(a, b) (uint8_t)(((a) + (b) + 1) >> 1)
static int v_i4(const uint8_t* r, int st, int mode, int L, int T, int TR, uint8_t* d)       /* 0: the mode needs samples that are not there */
{
	int i, k, e_[13], *e = e_ + 4;                                                /* e[-4..-1] left from below, e[0] corner, e[1..8] top */
	static const uint8_t needT = 1 << 0 | 1 << 3 | 1 << 7; int z;
	if ((mode < 8 && needT >> mode & 1 && !T) || (mode == 1 && !L) || (mode == 8 && !L) || (mode >= 4 && mode <= 6 && !(L && T))) return 0;
	for (i = 0; i < 4; i++) { e[-1 - i] = L ? r[i * st - 1] : 0; e[1 + i] = T ? r[i - st] : 0; e[5 + i] = TR ? r[4 + i - st] : T ? r[3 - st] : 0; }
	e[0] = L && T ? r[-st - 1] : 0;
	for (i = 0; i < 4; i++) for (k = 0; k < 4; k++) {
		uint8_t* q = d + 16 * i + k;
		switch (mode) {
		case 0: *q = (uint8_t)e[1 + k]; break;
		case 1: *q = (uint8_t)e[-1 - i]; break;
		case 2: *q = (uint8_t)(L && T ? (e[1] + e[2] + e[3] + e[4] + e[-1] + e[-2] + e[-3] + e[-4] + 4) >> 3 : L ? (e[-1] + e[-2] + e[-3] + e[-4] + 2) >> 2 :
			T ? (e[1] + e[2] + e[3] + e[4] + 2) >> 2 : 128); break;
		case 3: *q = i + k == 6 ? V3(e[7], e[8], e[8]) : V3(e[1 + i + k], e[2 + i + k], e[3 + i + k]); break;
		case 4: z = k - i; *q = V3(e[z - 1], e[z], e[z + 1]); break;
		case 5: z = 2 * k - i;
			*q = z >= 0 ? (z & 1 ? V3(e[k - (i >> 1) - 1], e[k - (i >> 1)], e[k - (i >> 1) + 1]) : V2(e[k - (i >> 1)], e[k - (i >> 1) + 1])) :
				z == -1 ? V3(e[-1], e[0], e[1]) : V3(e[-i], e[1 - i], e[2 - i]); break;
		case 6: z = 2 * i - k;
			*q = z >= 0 ? (z & 1 ? V3(e[-(i - (k >> 1)) + 1], e[-(i - (k >> 1))], e[-(i - (k >> 1)) - 1]) : V2(e[-(i - (k >> 1))], e[-(i - (k >> 1)) - 1])) :
				z == -1 ? V3(e[-1], e[0], e[1]) : V3(e[k], e[k - 1], e[k - 2]); break;
		case 7: z = k + (i >> 1); *q = i & 1 ? V3(e[1 + z], e[2 + z], e[3 + z]) : V2(e[1 + z], e[2 + z]); break;
		default: z = k + 2 * i; { int y = i + (k >> 1);
			*q = z > 5 ? (uint8_t)e[-4] : z == 5 ? V3(e[-3], e[-4], e[-4]) : z & 1 ? V3(e[-1 - y], e[-2 - y], e[-3 - y]) : V2(e[-1 - y], e[-2 - y]); }
		}
	}
	return 1;
}

/* ---- one macroblock */
typedef struct { int l4[16][16], ldc[16], cdc[2][4], cac[2][4][16]; uint8_t pc[2][256]; int mvd[4][2], rem[16]; } vres;
static const uint8_t v_bx[16] = { 0,1,0,1,2,3,2,3,0,1,0,1,2,3,2,3 }, v_by[16] = { 0,0,1,1,0,0,1,1,2,2,3,3,2,2,3,3 };

static void v_chroma(venc* e, vmb* m, vres* R, int cx, int cy)                        /* residual of both chroma planes on R->pc; sets cbp's chroma part */
{
	int c, k, i, any = 0, anyac = 0, st = VST / 2, q = e->qpc, w[16], t[2][4][16];
	for (c = 0; c < 2; c++) {
		const uint8_t* s = e->src[1 + c] + cy * 8 * (VW / 2) + cx * 8; int dc[4], a, b, f, g, sh = 16 + q / 6, rd = (1 << sh) / (m->intra ? 3 : 6), z = 0;
		for (k = 0; k < 4; k++) {
			v_fdct(w, s + (k >> 1) * 4 * (VW / 2) + (k & 1) * 4, VW / 2, R->pc[c] + (k >> 1) * 64 + (k & 1) * 4, 16);
			dc[k] = w[0]; m->nzc[c][k] = (uint8_t)v_quant(w, R->cac[c][k], q, m->intra, 1); anyac |= m->nzc[c][k];
		}
		a = dc[0] + dc[1]; b = dc[0] - dc[1]; f = dc[2] + dc[3]; g = dc[2] - dc[3]; dc[0] = a + f; dc[1] = b + g; dc[2] = a - f; dc[3] = b - g;
		for (k = 0; k < 4; k++) { int l = (v_abs(dc[k]) * v_mf[q % 6][0] + rd) >> sh; R->cdc[c][k] = dc[k] < 0 ? -l : l; z |= l; }
		if (z) { m->dcc |= (uint8_t)(1 << c); any = 1; }
	}
	m->cbp = (uint8_t)((m->cbp & 15) | (anyac ? 32 : any ? 16 : 0));
	if (!anyac) memset(m->nzc, 0, sizeof m->nzc);
	for (c = 0; c < 2; c++) {
		int *l = R->cdc[c], a = l[0] + l[1], b = l[0] - l[1], f = l[2] + l[3], g = l[2] - l[3], d[4]; uint8_t* r = e->rec[1 + c] + cy * 8 * st + cx * 8;
		d[0] = a + f; d[1] = b + g; d[2] = a - f; d[3] = b - g;
		for (k = 0; k < 4; k++) {
			for (i = 0; i < 16; i++) t[c][k][i] = 0;
			if (m->nzc[c][k]) v_dequant(R->cac[c][k], t[c][k], q, 1);
			t[c][k][0] = (d[k] * v_v[q % 6][0] * (1 << q / 6)) >> 1;
			v_idct(t[c][k], r + (k >> 1) * 4 * st + (k & 1) * 4, st, R->pc[c] + (k >> 1) * 64 + (k & 1) * 4, 16);
		}
	}
}
static int v_modeat(const venc* e, int cx, int cy, int x, int y, const int8_t* cur)   /* intra 4x4 mode of a block beside; -1 not there */
{
	const vmb* m; int mx = cx, my = cy;
	if (x < 0) { mx--; x += 4; }
	if (y < 0) { my--; y += 4; }
	if (mx == cx && my == cy) return cur[y * 4 + x];
	if (mx < 0 || my < 0) return -1;
	m = &e->mb[my * VMW + mx]; return m->i4 ? m->m4[y * 4 + x] : 2;
}
static void v_code_mb(venc* e, vmb* m, vres* R, int cx, int cy, int p)
{
	vbits* o = &e->o; const vmb *A = cx ? m - 1 : 0, *B = cy ? m - VMW : 0; int i, k, c, z[16];
	if (p) {
		v_enc(o, 11 + (A && !A->skip) + (B && !B->skip), m->skip);
		if (m->skip) return;
		v_enc(o, 14, m->intra);
	}
	if (m->intra) {
		int b = p ? 17 : 3;
		v_enc(o, p ? 17 : 3 + (A && !A->i4) + (B && !B->i4), m->i16);
		if (m->i16) {
			v_term(o, 0); v_enc(o, b + (p ? 1 : 3), (m->cbp & 15) != 0); v_enc(o, b + (p ? 2 : 4), m->cbp > 15);
			if (m->cbp > 15) v_enc(o, b + (p ? 2 : 5), m->cbp > 31);
			v_enc(o, b + (p ? 3 : 6), m->i16m >> 1); v_enc(o, b + (p ? 3 : 7), m->i16m & 1);
		} else for (i = 0; i < 16; i++) {
			v_enc(o, 68, R->rem[i] < 0);
			if (R->rem[i] >= 0) for (k = 0; k < 3; k++) v_enc(o, 69, R->rem[i] >> k & 1);
		}
		v_enc(o, 64 + (A && A->intra && A->cmode) + (B && B->intra && B->cmode), m->cmode > 0);
		if (m->cmode) { v_enc(o, 67, m->cmode > 1); if (m->cmode > 1) v_enc(o, 67, m->cmode > 2); }
	} else {
		v_enc(o, 15, 0); v_enc(o, 16, m->p8);
		if (m->p8) for (i = 0; i < 4; i++) v_enc(o, 21, 1);
		for (i = 0; i < (m->p8 ? 4 : 1); i++) for (c = 0; c < 2; c++) {
			const vmb *a = i & 1 ? m : A, *b = i & 2 ? m : B; int s = 0, d = R->mvd[i][c], q = v_abs(d), base = c ? 47 : 40;
			if (a) s += c ? a->mvdy[i ^ 1] : a->mvdx[i ^ 1];
			if (b) s += c ? b->mvdy[i ^ 2] : b->mvdx[i ^ 2];
			v_enc(o, base + (s < 3 ? 0 : s > 32 ? 2 : 1), q > 0);
			for (k = 1; k <= q && k < 9; k++) v_enc(o, base + (k < 4 ? k + 2 : 6), q > k);
			if (q >= 9) v_expgolomb(o, q - 9, 3);
			if (q) v_byp(o, d < 0);
			q = q > 255 ? 255 : q;
			for (k = 0; k < 4; k++) if (k == i || !m->p8) { if (c) m->mvdy[k] = (uint8_t)q; else m->mvdx[k] = (uint8_t)q; }
		}
	}
	if (!m->i16) {
		for (i = 0; i < 4; i++) {
			const vmb *a = i & 1 ? m : A, *b = i & 2 ? m : B;
			v_enc(o, 73 + (a && !(a->cbp >> (i ^ 1) & 1)) + 2 * (b && !(b->cbp >> (i ^ 2) & 1)), m->cbp >> i & 1);
		}
		v_enc(o, 77 + (A && A->cbp > 15) + 2 * (B && B->cbp > 15), m->cbp > 15);
		if (m->cbp > 15) v_enc(o, 81 + (A && A->cbp > 31) + 2 * (B && B->cbp > 31), m->cbp > 31);
	}
	if (!m->cbp && !m->i16) return;
	v_enc(o, 60, 0);                                                              /* mb_qp_delta: one qp for the whole picture */
#define VCBF(cat, a, b, x) v_enc(o, 85 + 4 * (cat) + (A_ ? (a) : m->intra) + 2 * (B_ ? (b) : m->intra), x)
	if (m->i16) {
		const vmb *A_ = A, *B_ = B; VCBF(0, A->dc, B->dc, m->dc);
		if (m->dc) { for (i = 0; i < 16; i++) z[i] = R->ldc[v_zig[i]]; v_resid(o, z, 16, 0); }
	}
	for (i = 0; i < 16; i++) if (m->cbp >> (i >> 2) & 1) {
		int x = v_bx[i], y = v_by[i], n = y * 4 + x, f = m->i16; const vmb *A_ = x ? m : A, *B_ = y ? m : B;
		VCBF(f ? 1 : 2, A_->nz[x ? n - 1 : n + 3], B_->nz[y ? n - 4 : n + 12], m->nz[n]);
		if (m->nz[n]) { for (k = f; k < 16; k++) z[k - f] = R->l4[n][v_zig[k]]; v_resid(o, z, 16 - f, f ? 1 : 2); }
	}
	if (m->cbp > 15) for (c = 0; c < 2; c++) {
		const vmb *A_ = A, *B_ = B; VCBF(3, A->dcc >> c & 1, B->dcc >> c & 1, m->dcc >> c & 1);
		if (m->dcc >> c & 1) v_resid(o, R->cdc[c], 4, 3);
	}
	if (m->cbp > 31) for (c = 0; c < 2; c++) for (i = 0; i < 4; i++) {
		const vmb *A_ = i & 1 ? m : A, *B_ = i & 2 ? m : B; VCBF(4, A_->nzc[c][i ^ 1], B_->nzc[c][i ^ 2], m->nzc[c][i]);
		if (m->nzc[c][i]) { for (k = 1; k < 16; k++) z[k - 1] = R->cac[c][i][v_zig[k]]; v_resid(o, z, 15, 4); }
	}
}
static void v_mb(venc* e, int cx, int cy, int p)
{
	static const uint8_t c2l[4] = { 2, 1, 0, 3 };                                /* chroma modes DC H V plane as v_i16's */
	vmb *m = &e->mb[cy * VMW + cx], *old = &e->old[cy * VMW + cx]; vres R; int x = cx * 16, y = cy * 16, L = cx > 0, T = cy > 0, i, k, best = 1 << 30, how = 0;
	const uint8_t* s = e->src[0] + y * VW + x; uint8_t *r = e->rec[0] + y * VST + x, P[256], Q[256], tp[256]; int lam = e->lambda, w[16], mv8[4][2], mv16[2] = {0, 0}, c;
	memset(m, 0, sizeof *m); memset(&R, 0, sizeof R);
	if (p) {
		int pm[2], sk[2], cand[4][2], n = 0, c8 = lam * 6, b;
		v_skipmv(e, cx, cy, sk); v_mvp(e, cx, cy, 0, 2, pm);
		for (i = 0; i < 4; i++) { cand[i][0] = cand[i][1] = 0; }
		cand[n][0] = old->mv[0][0]; cand[n++][1] = old->mv[0][1]; cand[n][0] = sk[0]; cand[n++][1] = sk[1];
		if (L) { cand[n][0] = m[-1].mv[1][0]; cand[n++][1] = m[-1].mv[1][1]; }
		if (T) { cand[n][0] = m[-VMW].mv[2][0]; cand[n++][1] = m[-VMW].mv[2][1]; }
		best = v_search(e, x, y, 16, pm, (const int (*)[2])cand, n, mv16) + lam; how = 1;
		if (sk[0] >= 4 * (-x - 24) && sk[0] <= 4 * (VW - 16 - x + 24) && sk[1] >= 4 * (-y - 24) && sk[1] <= 4 * (VH - 16 - y + 24)) {
			v_pred(e, x, y, 16, sk[0], sk[1], P, 16); b = v_satd(s, VW, P, 16, 16);
			if (b <= best) { best = b; mv16[0] = sk[0]; mv16[1] = sk[1]; }
		}
		if (best > 16 * lam) {
			cand[0][0] = mv16[0]; cand[0][1] = mv16[1];
			for (i = 0; i < 4; i++) {                                             /* each predicts from the ones before it */
				int q[2]; v_mvp(e, cx, cy, i, 1, q); c8 += v_search(e, x + (i & 1) * 8, y + (i >> 1) * 8, 8, q, (const int (*)[2])cand, n, mv8[i]);
				m->mv[i][0] = (int16_t)mv8[i][0]; m->mv[i][1] = (int16_t)mv8[i][1];
			}
			if (c8 < best) { best = c8; how = 2; }
		}
		best -= 3 * lam;
	}
	/* intra 16x16 */
	for (k = 0; k < 4; k++) {
		if ((k == 0 && !T) || (k == 1 && !L) || (k == 3 && !(L && T))) continue;
		v_i16(r, VST, 16, k, L, T, tp); c = v_satd(s, VW, tp, 16, 16) + lam * 4;
		if (c < best) { best = c; how = 3; m->i16m = (uint8_t)k; memcpy(Q, tp, 256); }
	}
	if (!p || how == 3 || best > 40 * lam) {                                      /* intra 4x4: predicts from its own reconstruction, so it is made while it is tried */
		int sum = lam * 12, l4[16][16], rem[16]; int8_t md[16]; uint8_t nz[16], keep[16 * 16];
		for (i = 0; i < 16; i++) memcpy(keep + 16 * i, r + i * VST, 16);
		for (i = 0; i < 16 && sum < best; i++) {
			int bx = v_bx[i], by = v_by[i], n = by * 4 + bx, l = L || bx, t = T || by, tr, a = v_modeat(e, cx, cy, bx - 1, by, md), b = v_modeat(e, cx, cy, bx, by - 1, md);
			int mp = a < 0 || b < 0 ? 2 : a < b ? a : b, bc = 1 << 30, bm = 2; uint8_t pb[64 + 16], bp[64 + 16], *rb = r + by * 4 * VST + bx * 4;
			tr = by == 0 ? (bx < 3 ? T : T && cx < VMW - 1) : i == 1 || i == 2 || i == 4 || i == 6 || i == 8 || i == 9 || i == 10 || i == 12 || i == 14 ? !(i == 1 && !T) : 0;
			for (k = 0; k < 9; k++) {
				if (!v_i4(rb, VST, k, l, t, tr && t, pb)) continue;
				c = v_satd(s + by * 4 * VW + bx * 4, VW, pb, 16, 4) + (k == mp ? 0 : 3 * lam);
				if (c < bc) { bc = c; bm = k; memcpy(bp, pb, 64); }
			}
			md[n] = (int8_t)bm; rem[i] = bm == mp ? -1 : bm < mp ? bm : bm - 1; sum += bc;
			v_fdct(w, s + by * 4 * VW + bx * 4, VW, bp, 16); nz[n] = (uint8_t)v_quant(w, l4[n], e->qp, 1, 0);
			memset(w, 0, sizeof w); if (nz[n]) v_dequant(l4[n], w, e->qp, 0);
			v_idct(w, rb, VST, bp, 16);
		}
		if (i == 16 && sum < best) {
			how = 4; memcpy(R.l4, l4, sizeof l4); memcpy(R.rem, rem, sizeof rem); memcpy(m->m4, md, 16); memcpy(m->nz, nz, 16);
		} else for (i = 0; i < 16; i++) memcpy(r + i * VST, keep + 16 * i, 16);
	}
	m->intra = how >= 3; m->i16 = how == 3; m->i4 = how == 4; m->p8 = how == 2;
	if (m->intra) {
		int bc = 1 << 30; memset(m->mv, 0, sizeof m->mv);
		for (k = 0; k < 4; k++) {
			int v = c2l[k];
			if ((v == 0 && !T) || (v == 1 && !L) || (v == 3 && !(L && T))) continue;
			for (i = c = 0; i < 2; i++) { v_i16(e->rec[1 + i] + cy * 8 * (VST / 2) + cx * 8, VST / 2, 8, v, L, T, tp + 8 * i); c += v_satd(e->src[1 + i] + cy * 8 * (VW / 2) + cx * 8, VW / 2, tp + 8 * i, 16, 8); }
			if (c + lam * k < bc) { bc = c + lam * k; m->cmode = (uint8_t)k; for (i = 0; i < 8; i++) { memcpy(R.pc[0] + 16 * i, tp + 16 * i, 8); memcpy(R.pc[1] + 16 * i, tp + 16 * i + 8, 8); } }
		}
	} else {
		int q[2];
		for (i = 0; i < 4; i++) {
			const int* v = how == 2 ? mv8[i] : mv16; int bx = (i & 1) * 8, by = (i >> 1) * 8;
			if (how == 2 || !i) { if (how != 2) for (k = 0; k < 4; k++) { m->mv[k][0] = (int16_t)mv16[0]; m->mv[k][1] = (int16_t)mv16[1]; }
				v_mvp(e, cx, cy, i, how == 2 ? 1 : 2, q); R.mvd[i][0] = v[0] - q[0]; R.mvd[i][1] = v[1] - q[1]; }
			v_pred(e, x + bx, y + by, 8, v[0], v[1], Q + 16 * by + bx, 16);
			for (k = 0; k < 2; k++) v_predc(e, 1 + k, (x + bx) / 2, (y + by) / 2, 4, v[0], v[1], R.pc[k] + 8 * by + bx / 2, 16);
		}
	}
	if (how == 3) {
		int dc[16], sh = 16 + e->qp / 6, f = (1 << sh) / 3, any = 0, q = e->qp, t[16][16]; m->i16 = 1;
		for (i = 0; i < 16; i++) { v_fdct(w, s + (i >> 2) * 4 * VW + (i & 3) * 4, VW, Q + (i >> 2) * 64 + (i & 3) * 4, 16); dc[i] = w[0]; m->nz[i] = (uint8_t)v_quant(w, R.l4[i], q, 1, 1); any |= m->nz[i]; }
		if (any) m->cbp = 15; else memset(m->nz, 0, 16);
		v_had4(dc);
		for (i = 0; i < 16; i++) { int l = ((v_abs(dc[i]) >> 1) * v_mf[q % 6][0] + f) >> sh; R.ldc[i] = dc[i] < 0 ? -l : l; if (l) m->dc = 1; }
		memcpy(dc, R.ldc, sizeof dc); v_had4(dc);
		for (i = 0; i < 16; i++) {
			memset(t[i], 0, sizeof t[i]); if (m->nz[i]) v_dequant(R.l4[i], t[i], q, 1);
			k = dc[i] * v_v[q % 6][0]; t[i][0] = q >= 12 ? k * (1 << (q / 6 - 2)) : (k + (1 << (1 - q / 6))) >> (2 - q / 6);
			v_idct(t[i], r + (i >> 2) * 4 * VST + (i & 3) * 4, VST, Q + (i >> 2) * 64 + (i & 3) * 4, 16);
		}
	} else if (how == 4) { for (i = 0; i < 16; i++) if (m->nz[i]) m->cbp |= (uint8_t)(1 << ((i >> 3) * 2 + (i >> 1 & 1))); }
	else {
		for (i = 0; i < 4; i++) {
			int sum = 0;
			for (k = 0; k < 4; k++) {
				int n = (i >> 1) * 8 + (i & 1) * 2 + (k >> 1) * 4 + (k & 1), j;
				v_fdct(w, s + (n >> 2) * 4 * VW + (n & 3) * 4, VW, Q + (n >> 2) * 64 + (n & 3) * 4, 16); m->nz[n] = (uint8_t)v_quant(w, R.l4[n], e->qp, 0, 0);
				for (j = 0; j < 16; j++) if (R.l4[n][v_zig[j]]) sum += v_abs(R.l4[n][v_zig[j]]) > 1 ? 9 : j < 6 ? 2 : 1;
			}
			if (sum > 3) m->cbp |= (uint8_t)(1 << i);                              /* a few lone small values are not worth their bits */
			else for (k = 0; k < 4; k++) m->nz[(i >> 1) * 8 + (i & 1) * 2 + (k >> 1) * 4 + (k & 1)] = 0;
		}
		for (i = 0; i < 16; i++) {
			memset(w, 0, sizeof w); if (m->nz[i]) v_dequant(R.l4[i], w, e->qp, 0);
			v_idct(w, r + (i >> 2) * 4 * VST + (i & 3) * 4, VST, Q + (i >> 2) * 64 + (i & 3) * 4, 16);
		}
	}
	v_chroma(e, m, &R, cx, cy);
	if (how == 1 && !m->cbp) { int sk[2]; v_skipmv(e, cx, cy, sk); m->skip = mv16[0] == sk[0] && mv16[1] == sk[1]; }
	v_code_mb(e, m, &R, cx, cy, p);
}

/* ---- deblocking (8.7) */
static const uint8_t v_alpha[52] = { 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,4,4,5,6,7,8,9,10,12,13,15,17,20,22,25,28,32,36,40,45,50,56,63,71,80,90,101,113,127,144,162,182,203,226,255,255 };
static const uint8_t v_beta[52] = { 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,2,2,2,3,3,3,3,4,4,4,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13,14,14,15,15,16,16,17,17,18,18 };
static const uint8_t v_tc0[52][3] = { {0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},{0,0,0},
	{0,0,1},{0,0,1},{0,0,1},{0,0,1},{0,1,1},{0,1,1},{1,1,1},{1,1,1},{1,1,1},{1,1,1},{1,1,2},{1,1,2},{1,1,2},{1,1,2},{1,2,3},{1,2,3},{2,2,3},{2,2,4},{2,3,4},{2,3,4},{3,3,5},{3,4,6},{3,4,6},
	{4,5,7},{4,5,8},{4,6,9},{5,7,10},{6,8,11},{6,8,13},{7,10,14},{8,11,16},{9,12,18},{10,13,20},{11,15,23},{13,17,25} };
static void v_edge(uint8_t* q, int d, int s, int n, int bs, int qp, int chroma)        /* n samples along s; d steps across the edge */
{
	int a = v_alpha[qp], b = v_beta[qp], i, t0 = bs < 4 ? v_tc0[qp][bs - 1] : 0;
	for (i = 0; i < n; i++, q += s) {
		int p0 = q[-d], p1 = q[-2 * d], q0 = q[0], q1 = q[d], p2, q2, ap, aq;
		if (v_abs(p0 - q0) >= a || v_abs(p1 - p0) >= b || v_abs(q1 - q0) >= b) continue;
		if (chroma) {
			if (bs == 4) { q[-d] = (uint8_t)((2 * p1 + p0 + q1 + 2) >> 2); q[0] = (uint8_t)((2 * q1 + q0 + p1 + 2) >> 2); }
			else { int t = v_med(-t0 - 1, t0 + 1, ((q0 - p0) * 4 + p1 - q1 + 4) >> 3); q[-d] = (uint8_t)v_clip(p0 + t); q[0] = (uint8_t)v_clip(q0 - t); }
			continue;
		}
		p2 = q[-3 * d]; q2 = q[2 * d]; ap = v_abs(p2 - p0) < b; aq = v_abs(q2 - q0) < b;
		if (bs == 4) {
			int sm = v_abs(p0 - q0) < (a >> 2) + 2;
			if (ap && sm) { int p3 = q[-4 * d]; q[-d] = (uint8_t)((p2 + 2 * p1 + 2 * p0 + 2 * q0 + q1 + 4) >> 3); q[-2 * d] = (uint8_t)((p2 + p1 + p0 + q0 + 2) >> 2); q[-3 * d] = (uint8_t)((2 * p3 + 3 * p2 + p1 + p0 + q0 + 4) >> 3); }
			else q[-d] = (uint8_t)((2 * p1 + p0 + q1 + 2) >> 2);
			if (aq && sm) { int q3 = q[3 * d]; q[0] = (uint8_t)((p1 + 2 * p0 + 2 * q0 + 2 * q1 + q2 + 4) >> 3); q[d] = (uint8_t)((p0 + q0 + q1 + q2 + 2) >> 2); q[2 * d] = (uint8_t)((2 * q3 + 3 * q2 + q1 + q0 + p0 + 4) >> 3); }
			else q[0] = (uint8_t)((2 * q1 + q0 + p1 + 2) >> 2);
		} else {
			int tc = t0 + ap + aq, t = v_med(-tc, tc, ((q0 - p0) * 4 + p1 - q1 + 4) >> 3);
			q[-d] = (uint8_t)v_clip(p0 + t); q[0] = (uint8_t)v_clip(q0 - t);
			if (ap) q[-2 * d] = (uint8_t)(p1 + v_med(-t0, t0, (p2 + ((p0 + q0 + 1) >> 1) - 2 * p1) >> 1));
			if (aq) q[d] = (uint8_t)(q1 + v_med(-t0, t0, (q2 + ((p0 + q0 + 1) >> 1) - 2 * q1) >> 1));
		}
	}
}
static void v_deblock(venc* e)
{
	int cx, cy, dir, ed, i, c;
	for (cy = 0; cy < VMH; cy++) for (cx = 0; cx < VMW; cx++) {
		const vmb* m = &e->mb[cy * VMW + cx];
		for (dir = 0; dir < 2; dir++) for (ed = 0; ed < 4; ed++) {
			const vmb* a = ed ? m : dir ? m - VMW : m - 1; int st = VST, x = cx * 16, y = cy * 16;
			if (!ed && !(dir ? cy : cx)) continue;
			for (i = 0; i < 4; i++) {
				int n = dir ? ed * 4 + i : i * 4 + ed, o = ed ? (dir ? n - 4 : n - 1) : (dir ? n + 12 : n + 3), bs;
				const int16_t *u = m->mv[(n >> 3) * 2 + (n >> 1 & 1)], *v = a->mv[(o >> 3) * 2 + (o >> 1 & 1)];
				bs = m->intra || a->intra ? (ed ? 3 : 4) : m->nz[n] || a->nz[o] ? 2 : v_abs(u[0] - v[0]) >= 4 || v_abs(u[1] - v[1]) >= 4;
				if (!bs) continue;
				v_edge(e->rec[0] + (y + (dir ? ed * 4 : i * 4)) * st + x + (dir ? i * 4 : ed * 4), dir ? st : 1, dir ? 1 : st, 4, bs, e->qp, 0);
				if (!(ed & 1)) for (c = 1; c < 3; c++)
					v_edge(e->rec[c] + (y / 2 + (dir ? ed * 2 : i * 2)) * (st / 2) + x / 2 + (dir ? i * 2 : ed * 2), dir ? st / 2 : 1, dir ? 1 : st / 2, 2, bs, e->qpc, 1);
			}
		}
	}
}

/* ---- the units of one picture */
static void v_hrd(vbits* o) { v_ue(o, 0); v_u(o, 1, 4); v_u(o, 3, 4); v_ue(o, 15624); v_ue(o, 15624); v_u(o, 0, 1); v_u(o, 17, 5); v_u(o, 6, 5); v_u(o, 6, 5); v_u(o, 24, 5); }
static void v_heads(venc* e, int since)                                               /* since: pictures since the last whole one before this */
{
	vbits* o = &e->o;
	v_unit(o, 0x09); v_u(o, e->idr ? 0 : 1, 3); v_end(o);
	if (e->idr) {
		v_unit(o, 0x27); v_u(o, 77, 8); v_u(o, 0x40, 8); v_u(o, 21, 8); v_ue(o, 0); v_ue(o, 2); v_ue(o, 2); v_ue(o, 1); v_u(o, 0, 1);
		v_ue(o, VMW - 1); v_ue(o, VMH - 1); v_u(o, 1, 1); v_u(o, 0, 2); v_u(o, 1, 1);    /* whole pictures, no direct 8x8, no crop, VUI: */
		v_u(o, 1, 1); v_u(o, 1, 8); v_u(o, 2, 2); v_u(o, 1, 1); v_u(o, 5, 3); v_u(o, 1, 1); v_u(o, 0, 2);          /* square pixels, full range */
		v_u(o, 1, 1); v_u(o, 4004, 32); v_u(o, 240000, 32); v_u(o, 1, 1); v_u(o, 1, 1); v_hrd(o); v_u(o, 1, 1); v_hrd(o); v_u(o, 0, 1); v_u(o, 1, 1); v_u(o, 0, 1); v_end(o);
		v_unit(o, 0x28); v_ue(o, 0); v_ue(o, 0); v_u(o, 1, 1); v_u(o, 0, 1); v_ue(o, 0); v_ue(o, 0); v_ue(o, 0); v_u(o, 0, 3); v_se(o, 0); v_se(o, 0); v_se(o, 0); v_u(o, 0, 3); v_end(o);
		v_unit(o, 0x06); v_u(o, 0, 8); v_u(o, 10, 8); v_ue(o, 0); v_u(o, 90000, 18); v_u(o, 0, 18); v_u(o, 90000, 18); v_u(o, 0, 18); v_u(o, 64, 7); v_end(o);
	}
	v_unit(o, 0x06); v_u(o, 1, 8); v_u(o, 3, 8); v_u(o, 2 * since, 7); v_u(o, 0, 7); v_u(o, 0, 4); v_u(o, 0, 1); v_u(o, 16, 5); v_end(o);
}
static int64_t v_picture(venc* e, const uint8_t* yuv, int qp, int since, uint8_t* out, int64_t cap)
{
	vbits* o = &e->o; int cx, cy, p = !e->idr;
	memset(o, 0, sizeof *o); o->b = out; o->cap = cap; e->qp = qp; e->qpc = v_qpc[qp];
	{ int k = (qp - 12) / 3, r = (qp - 12) % 3; static const int t[3] = { 4, 5, 6 }; if (qp < 12) { k = 0; r = 0; } e->lambda = (t[r] << (k / 2)) * (k & 1 ? 181 : 128) / 512; if (e->lambda < 1) e->lambda = 1; }
	e->src[0] = yuv; e->src[1] = yuv + VW * VH; e->src[2] = yuv + VW * VH * 5 / 4;
	v_heads(e, since);
	v_unit(o, e->idr ? 0x25 : 0x21); v_ue(o, 0); v_ue(o, e->idr ? 7 : 5); v_ue(o, 0); v_u(o, e->frame_num & 63, 6);
	if (e->idr) v_ue(o, e->idr_id & 1); else v_u(o, 0, 2);
	if (e->idr) v_u(o, 0, 2); else { v_u(o, 0, 1); v_ue(o, 0); }
	v_se(o, qp - 26); while (o->nacc) v_bit(o, 1);
	v_start(o, qp, p);
	for (cy = 0; cy < VMH; cy++) for (cx = 0; cx < VMW; cx++) { v_mb(e, cx, cy, p); v_term(o, cy == VMH - 1 && cx == VMW - 1); }
	while (o->nacc) v_bit(o, 0);
	return o->n;
}

API void* lsw_h264_open(void)
{
	venc* e = calloc(1, sizeof *e); int i; if (!e) abort();
	for (i = 0; i < 9; i++) { e->mem[i] = calloc(VRH + 1, VST); if (!e->mem[i]) abort(); }
	return e;
}
API void lsw_h264_close(void* h) { venc* e = h; int i; for (i = 0; i < 9; i++) free(e->mem[i]); free(e); }
static void v_planes(venc* e, int odd)
{
	int i, c; for (i = 0; i < 6; i++) { c = i % 3; (((i / 3) ^ odd) ? e->ref : e->rec)[c] = e->mem[i] + (c ? VPAD / 2 * (VST / 2) + VPAD / 2 : VPAD * VST + VPAD); }
	e->hb = e->mem[6] + VPAD * VST + VPAD; e->hh = e->mem[7] + VPAD * VST + VPAD; e->hj = e->mem[8] + VPAD * VST + VPAD;
}
/* Encode picture `num` of a movie (planar 4:2:0, full range), as a whole one if idr, with quantiser qp or, while it takes more than most
 * bytes, a coarser one. since: pictures since the last whole one before this (0 for the movie's first); ids: whole ones before it. Returns the bytes (more than cap: out is too small);
 * *used the quantiser, rec (may be 0) the decoded picture. */
API int64_t lsw_h264_picture(void* h, const uint8_t* yuv, int64_t num, int64_t idr, int64_t since, int64_t ids, int64_t qp, int64_t most, uint8_t* out, int64_t cap, int64_t* used, uint8_t* rec)
{
	venc* e = h; int64_t n; int c, y;
	v_planes(e, (int)(num & 1)); e->idr = idr != 0; e->frame_num = idr ? 0 : (int)since; e->idr_id = (int)ids;
	if (!idr) v_halves(e);
	memcpy(e->old, e->mb, sizeof e->mb);
	while ((n = v_picture(e, yuv, (int)qp, (int)since, out, cap)) > most && qp < 51) qp++;
	v_deblock(e); *used = qp;
	v_border(e->rec[0], VW, VH, VPAD, VST); for (c = 1; c < 3; c++) v_border(e->rec[c], VW / 2, VH / 2, VPAD / 2, VST / 2);
	if (rec) for (c = 0; c < 3; c++) for (y = 0; y < (c ? VH / 2 : VH); y++) { int w = c ? VW / 2 : VW; memcpy(rec, e->rec[c] + y * (c ? VST / 2 : VST), w); rec += w; }
	return n;
}
