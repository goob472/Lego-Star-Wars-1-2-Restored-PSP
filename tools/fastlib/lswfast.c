/* lswfast: the slow inner loops of the build scripts in C, called through LSW1-PSP/tools/fastlib.py (ctypes).
 *
 * Each function does the arithmetic of the Python code it stands in for, in doubles and in the same order, so the files that
 * are built stay the same to the last byte. Compile without contraction (-ffp-contract=off): a fused multiply-add rounds
 * differently. Without this library the scripts run their Python versions (slower, same output).
 *
 * Results that outlive a call come from an arena, freed as a whole by lsw_reset() at the start of a scene.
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

#define ABI 3
API int64_t lsw_abi(void) { return ABI; }

/* ---------------------------------------------------------------- memory */
struct chunk { struct chunk* next; };
static struct chunk* arena;

static void* keep(size_t n)
{
	struct chunk* c = malloc(sizeof(struct chunk) * 2 + n);
	if (!c) abort();
	c->next = arena; arena = c;
	return c + 2;
}

API void lsw_reset(void)
{
	while (arena) { struct chunk* c = arena; arena = c->next; free(c); }
}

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

/* math.hypot of two numbers (CPython's vector_norm) */
static double py_hypot(double x, double y)
{
	double v[2], max, h, s, csum = 1.0, f1 = 0.0, f2 = 0.0;
	int e, i;
	v[0] = fabs(x); v[1] = fabs(y); max = v[0] > v[1] ? v[0] : v[1];
	if (max == 0.0) return 0.0;
	frexp(max, &e);
	s = ldexp(1.0, -e);
	for (i = 0; i < 2; i++) {
		const double q = v[i] * s;
		const struct dd pr = two_prod(q, q);
		const double t = csum + pr.hi;
		f2 += (csum - t) + pr.hi; f1 += pr.lo; csum = t;
	}
	h = sqrt(csum - 1.0 + (f1 + f2));
	{
		const struct dd pr = two_prod(-h, h);
		const double t = csum + pr.hi;
		f2 += (csum - t) + pr.hi; f1 += pr.lo; csum = t;
	}
	h += (csum - 1.0 + (f1 + f2)) / (2.0 * h);
	return h / s;
}

API double lsw_hypot(double x, double y) { return py_hypot(x, y); }           /* for tests */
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

/* ---------------------------------------------------------------- face groups (gen_disp.plane_groups) */
struct pg {
	double n[3], d, lo[3], hi[3], area;
	int64_t facing, nt;
	const double (*t)[3][3];
};

static int main_axis(const double* n)
{
	const double a = fabs(n[0]), b = fabs(n[1]), c = fabs(n[2]);
	int ax = 0; double m = a;
	if (b > m) { ax = 1; m = b; }
	if (c > m) ax = 2;
	return ax;
}

/* v: the strips' vertices one after another, len: how many each strip has. -> number of groups, *out the groups */
API int64_t lsw_plane_groups(const double (*v)[3], const int32_t* len, int64_t ns, const double* m, double gap, struct pg** out)
{
	int64_t nv = 0, s, i, nt = 0; int a;
	double (*w)[3]; int32_t *grp; struct pg* g; struct keys keys; double (*tri)[3][3]; int64_t* at;
	const double det = m[0] * (m[5] * m[10] - m[6] * m[9]) - m[1] * (m[4] * m[10] - m[6] * m[8]) + m[2] * (m[4] * m[9] - m[5] * m[8]);
	for (s = 0; s < ns; s++) { nv += len[s]; if (len[s] > 2) nt += len[s] - 2; }
	*out = NULL;
	if (!nt) return 0;
	w = xmalloc(sizeof(*w) * nv); grp = xmalloc(sizeof(*grp) * nt);
	for (i = 0; i < nv; i++)
		for (a = 0; a < 3; a++) w[i][a] = v[i][0] * m[a] + v[i][1] * m[4 + a] + v[i][2] * m[8 + a] + m[12 + a];
	g = xmalloc(sizeof(*g) * nt); keys_init(&keys, (int32_t)nt);
	{
		const double (*W)[3] = (const double (*)[3])w; int64_t t = 0;
		for (s = 0; s < ns; W += len[s], s++) {
			for (i = 0; i + 2 < len[s]; i++, t++) {
				const double *A = W[i], *B = W[i + 1], *C = W[i + 2];
				const double u[3] = { B[0] - A[0], B[1] - A[1], B[2] - A[2] }, x[3] = { C[0] - A[0], C[1] - A[1], C[2] - A[2] };
				double n[3] = { u[1] * x[2] - u[2] * x[1], u[2] * x[0] - u[0] * x[2], u[0] * x[1] - u[1] * x[0] };
				const double l2 = n[0] * n[0] + n[1] * n[1] + n[2] * n[2];
				double l, d; int64_t k[4]; int32_t q; struct pg* e; int fs;
				if (l2 < 1e-14 || l2 != l2) { grp[t] = -1; continue; }
				l = sqrt(l2); n[0] /= l; n[1] /= l; n[2] /= l;
				fs = (i % 2 == 0 ? 1 : -1) * (det >= 0 ? 1 : -1);
				if (n[main_axis(n)] < 0) { n[0] = -n[0]; n[1] = -n[1]; n[2] = -n[2]; fs = -fs; }
				d = n[0] * A[0] + n[1] * A[1] + n[2] * A[2];
				for (a = 0; a < 3; a++) k[a] = dec_round(n[a], 100.0);
				k[3] = (int64_t)rint(d / gap);
				q = keys.n; grp[t] = keys_find(&keys, k, 1); e = g + grp[t];
				if (grp[t] == q) {
					for (a = 0; a < 3; a++) { e->n[a] = n[a]; e->lo[a] = e->hi[a] = A[a]; }
					e->d = d; e->area = 0.0; e->facing = 0; e->nt = 0;
				}
				e->facing += fs; e->nt++;
				for (a = 0; a < 3; a++) {
					if (A[a] < e->lo[a]) e->lo[a] = A[a]; if (A[a] > e->hi[a]) e->hi[a] = A[a];
					if (B[a] < e->lo[a]) e->lo[a] = B[a]; if (B[a] > e->hi[a]) e->hi[a] = B[a];
					if (C[a] < e->lo[a]) e->lo[a] = C[a]; if (C[a] > e->hi[a]) e->hi[a] = C[a];
				}
				e->area += l / 2;
			}
		}
	}
	if (keys.n) {
		struct pg* r = keep(sizeof(*r) * keys.n); int64_t used = 0;
		for (i = 0; i < keys.n; i++) used += g[i].nt;
		tri = keep(sizeof(*tri) * used); at = xmalloc(sizeof(*at) * keys.n);
		for (i = 0, used = 0; i < keys.n; i++) { r[i] = g[i]; r[i].t = (const double (*)[3][3])(tri + used); at[i] = used; used += g[i].nt; }
		{
			const double (*W)[3] = (const double (*)[3])w; int64_t t = 0;
			for (s = 0; s < ns; W += len[s], s++)
				for (i = 0; i + 2 < len[s]; i++, t++)
					if (grp[t] >= 0) memcpy(tri[at[grp[t]]++], W[i], sizeof(*tri));
		}
		free(at); *out = r;
	}
	i = keys.n;
	keys_free(&keys); free(g); free(grp); free(w);
	return i;
}

/* ---------------------------------------------------------------- do two groups cover a common area? (shapes_overlap) */
static int tri2_overlap(const double t[3][2], const double u[3][2])
{
	int p, i, k;
	for (p = 0; p < 2; p++) {
		const double (*P)[2] = p ? u : t;
		for (i = 0; i < 3; i++) {
			const double *a = P[i], *b = P[(i + 1) % 3];
			double nx = b[1] - a[1], ny = a[0] - b[0], l = py_hypot(nx, ny), t0, t1, u0, u1;
			if (l < 1e-12) continue;
			nx /= l; ny /= l;
			t0 = t1 = t[0][0] * nx + t[0][1] * ny; u0 = u1 = u[0][0] * nx + u[0][1] * ny;
			for (k = 1; k < 3; k++) {
				const double x = t[k][0] * nx + t[k][1] * ny, y = u[k][0] * nx + u[k][1] * ny;
				if (x < t0) t0 = x; if (x > t1) t1 = x;
				if (y < u0) u0 = y; if (y > u1) u1 = y;
			}
			if (t0 > u1 - 0.001 || u0 > t1 - 0.001) return 0;
		}
	}
	return 1;
}

/* lo, hi: only e's triangles that reach into this box, looked at along ax (coverpatch.clipped), or NULL: all */
static int shapes_overlap_in(const struct pg* e, const struct pg* f, int ax, const double* lo, const double* hi)
{
	const int o0 = ax == 0 ? 1 : 0, o1 = ax == 2 ? 1 : 2;
	int64_t i, j; int k;
	for (i = 0; i < e->nt; i++) {
		double t[3][2], x0, x1, y0, y1;
		for (k = 0; k < 3; k++) { t[k][0] = e->t[i][k][o0]; t[k][1] = e->t[i][k][o1]; }
		x0 = x1 = t[0][0]; y0 = y1 = t[0][1];
		for (k = 1; k < 3; k++) {
			if (t[k][0] < x0) x0 = t[k][0]; if (t[k][0] > x1) x1 = t[k][0];
			if (t[k][1] < y0) y0 = t[k][1]; if (t[k][1] > y1) y1 = t[k][1];
		}
		if (lo && !(x0 < hi[o0] && x1 > lo[o0] && y0 < hi[o1] && y1 > lo[o1])) continue;
		if (f->lo[o0] >= x1 || x0 >= f->hi[o0] || f->lo[o1] >= y1 || y0 >= f->hi[o1]) continue;
		for (j = 0; j < f->nt; j++) {
			double u[3][2], a0, a1, b0, b1;
			for (k = 0; k < 3; k++) { u[k][0] = f->t[j][k][o0]; u[k][1] = f->t[j][k][o1]; }
			a0 = a1 = u[0][0]; b0 = b1 = u[0][1];
			for (k = 1; k < 3; k++) {
				if (u[k][0] < a0) a0 = u[k][0]; if (u[k][0] > a1) a1 = u[k][0];
				if (u[k][1] < b0) b0 = u[k][1]; if (u[k][1] > b1) b1 = u[k][1];
			}
			if (a0 >= x1 || x0 >= a1 || b0 >= y1 || y0 >= b1) continue;
			if (tri2_overlap((const double (*)[2])t, (const double (*)[2])u)) return 1;
		}
	}
	return 0;
}

static int shapes_overlap(const struct pg* e, const struct pg* f, int ax) { return shapes_overlap_in(e, f, ax, NULL, NULL); }

API int64_t lsw_clipped_overlap(const struct pg* e, const struct pg* f, int64_t ax, const double* lo, const double* hi)
{
	return shapes_overlap_in(e, f, (int)ax, lo, hi);
}

/* does the point (x, y) lie in one of e's triangles, looked at along the axis other than o0 and o1 (its edges count)? */
static int inside(const struct pg* e, int o0, int o1, double x, double y)
{
	int64_t j; int k;
	for (j = 0; j < e->nt; j++) {
		const double (*t)[3] = e->t[j]; double c[3];
		for (k = 0; k < 3; k++) {
			const double *a = t[k], *b = t[(k + 1) % 3];
			c[k] = (b[o0] - a[o0]) * (y - a[o1]) - (b[o1] - a[o1]) * (x - a[o0]);
		}
		if ((c[0] >= 0 && c[1] >= 0 && c[2] >= 0) || (c[0] <= 0 && c[1] <= 0 && c[2] <= 0)) return 1;
	}
	return 0;
}

/* coverpatch.hidden: of 9 x 9 points of the box l..h, how many show surface e closer than reach in front of surface f's side sg */
API int64_t lsw_hidden(const struct pg* e, const struct pg* f, int64_t ax, double sg, double reach, const double* l, const double* h)
{
	const int o0 = ax == 0 ? 1 : 0, o1 = ax == 2 ? 1 : 2; int64_t k = 0; int i, j;
	for (i = 0; i < 9; i++) for (j = 0; j < 9; j++) {
		const double x = l[o0] + (i + .5) / 9 * (h[o0] - l[o0]), y = l[o1] + (j + .5) / 9 * (h[o1] - l[o1]);
		const double a = (e->d - (x * e->n[o0] + y * e->n[o1])) / e->n[ax], b = (f->d - (x * f->n[o0] + y * f->n[o1])) / f->n[ax];
		const double off = (a - b) * f->n[ax] * sg;
		if (off > 5e-4 && off <= reach && inside(f, o0, o1, x, y) && inside(e, o0, o1, x, y)) k++;
	}
	return k;
}

API int64_t lsw_shapes_overlap(const struct pg* e, const struct pg* f, int64_t ax) { return shapes_overlap(e, f, (int)ax); }

static double dot(const double* a, const double* b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

/* the boxes overlap by more than 5 mm along both axes other than ax */
static int boxes_meet(const struct pg* e, const struct pg* f, int ax)
{
	int a;
	for (a = 0; a < 3; a++) {
		const double h = f->hi[a] < e->hi[a] ? f->hi[a] : e->hi[a], l = f->lo[a] > e->lo[a] ? f->lo[a] : e->lo[a];
		if (a != ax && !(h - l > 0.005)) return 0;
	}
	return 1;
}

/* e's centre over the plane of f, along f's normal */
static double centre_off(const struct pg* e, const struct pg* f)
{
	const double c[3] = { (e->lo[0] + e->hi[0]) / 2, (e->lo[1] + e->hi[1]) / 2, (e->lo[2] + e->hi[2]) / 2 };
	return f->n[0] * c[0] + f->n[1] * c[1] + f->n[2] * c[2] - f->d;
}

/* The pairs of depth_layers' two loops that pass every test of position and shape, in the order the loops meet them.
 * guard 0: faces on one plane that overlap; guard 1: a face closely in front of another one (only faces with ok[]). */
API int64_t lsw_depth_pairs(const struct pg* const* e, const int32_t* inst, const int32_t* part, const int32_t* pose, const uint8_t* ok,
                            int64_t n, double gap, double guard_gap, int64_t guard, int32_t** out)
{
	struct keys keys; int32_t *of = xmalloc(sizeof(*of) * n), *first, *list, *fill, *cand; int64_t i, b, np = 0, cap = 1024;
	int32_t (*pairs)[2] = xmalloc(sizeof(*pairs) * cap);
	keys_init(&keys, (int32_t)n);
	for (i = 0; i < n; i++) {
		const int64_t k[4] = { dec_round(e[i]->n[0], 10.0), dec_round(e[i]->n[1], 10.0), dec_round(e[i]->n[2], 10.0), (int64_t)rint(e[i]->d / 0.05) };
		of[i] = keys_find(&keys, k, 1);
	}
	first = calloc(keys.n + 2, sizeof(*first)); list = xmalloc(sizeof(*list) * n); fill = xmalloc(sizeof(*fill) * (keys.n + 1)); cand = xmalloc(sizeof(*cand) * n);
	if (!first) abort();
	for (i = 0; i < n; i++) first[of[i] + 1]++;
	for (b = 0; b < keys.n; b++) first[b + 1] += first[b];
	memcpy(fill, first, sizeof(*fill) * keys.n);
	for (i = 0; i < n; i++) list[fill[of[i]]++] = (int32_t)i;
	for (b = 0; b < keys.n; b++) {
		int64_t nc = 0, nl = first[b + 1] - first[b], x, y; int s;
		memcpy(cand, list + first[b], sizeof(*cand) * nl); nc = nl;
		for (s = -1; s <= 1; s += 2) {
			int64_t k[4]; int32_t q;
			memcpy(k, keys.k[b], sizeof(k)); k[3] += s; q = keys_find(&keys, k, 0);
			if (q >= 0) { memcpy(cand + nc, list + first[q], sizeof(*cand) * (first[q + 1] - first[q])); nc += first[q + 1] - first[q]; }
		}
		for (x = 0; x < nl; x++) {
			const int32_t p = cand[x]; const struct pg* E = e[p]; int ax = main_axis(E->n);
			if (guard && (!ok[p] || !E->facing)) continue;
			for (y = guard ? 0 : x + 1; y < nc; y++) {
				const int32_t q = cand[y]; const struct pg* F = e[q];
				if (part[p] == part[q]) continue;
				if (guard) {
					double ahead;
					if (inst[p] == inst[q] && pose[p] != pose[q]) continue;
					if (dot(E->n, F->n) < 0.995) continue;
					if (!F->facing || (E->facing > 0) != (F->facing > 0)) continue;
					ahead = (E->facing > 0 ? 1 : -1) * centre_off(E, F);
					if (!(gap < ahead && ahead <= guard_gap)) continue;
				} else {
					if (inst[p] == inst[q]) continue;
					if (fabs(dot(E->n, F->n)) < 0.995) continue;
					if (fabs(centre_off(E, F)) > gap) continue;
				}
				if (!boxes_meet(E, F, ax) || !shapes_overlap(E, F, ax)) continue;
				if (np == cap) { cap *= 2; pairs = realloc(pairs, sizeof(*pairs) * cap); if (!pairs) abort(); }
				pairs[np][0] = p; pairs[np][1] = q; np++;
			}
		}
	}
	*out = keep(sizeof(*pairs) * (np + 1)); memcpy(*out, pairs, sizeof(*pairs) * np);
	free(pairs); free(cand); free(fill); free(list); free(first); free(of); keys_free(&keys);
	return np;
}

/* moverank.Planner.relation: 0 nothing, 1 in one plane (what "on" needs besides front()), 2 closely in front */
static int relation(const struct pg* e, const struct pg* f, int ax, double gap, double guard_gap)
{
	const double dt = dot(e->n, f->n); double off; int r;
	if (fabs(dt) < 0.995) return 0;
	off = centre_off(e, f);
	if (fabs(off) > guard_gap || !boxes_meet(e, f, ax)) return 0;
	if (fabs(off) <= gap) r = 1;
	else r = dt > 0 && e->facing && f->facing && (e->facing > 0) == (f->facing > 0) && off * (e->facing > 0 ? 1 : -1) > 0 ? 2 : 0;
	return r && shapes_overlap(e, f, ax) ? r : 0;
}

API void lsw_relations(const struct pg* e, const struct pg* const* f, int64_t n, double gap, double guard_gap, uint8_t* out)
{
	const int ax = main_axis(e->n); int64_t i;
	for (i = 0; i < n; i++) out[i] = (uint8_t)relation(e, f[i], ax, gap, guard_gap);
}

/* is any of the groups e closely in front of any of the groups f? */
API int64_t lsw_any_front(const struct pg* const* e, int64_t ne, const struct pg* const* f, int64_t nf, double gap, double guard_gap)
{
	int64_t i, j;
	for (i = 0; i < ne; i++) {
		const int ax = main_axis(e[i]->n);
		for (j = 0; j < nf; j++) if (relation(e[i], f[j], ax, gap, guard_gap) == 2) return 1;
	}
	return 0;
}

/* ---------------------------------------------------------------- boxes sorted in space, in blocks of 16 */
#define BLK 16
struct boxes {
	int64_t n, nb;
	int32_t* id;                       /* sorted -> given index */
	double (*lo)[3], (*hi)[3];         /* sorted */
	double (*blo)[3], (*bhi)[3];       /* per block */
	const double (*t)[3][3];           /* sorted triangles, or NULL */
	const struct pg** g;               /* sorted face groups, or NULL */
};

struct ord { uint64_t k; int32_t i; };
static int ord_cmp(const void* a, const void* b)
{
	const struct ord *x = a, *y = b;
	return x->k < y->k ? -1 : x->k > y->k ? 1 : x->i - y->i;
}

static struct boxes* boxes_make(const double (*lo)[3], const double (*hi)[3], int64_t n)
{
	struct boxes* b = keep(sizeof(*b)); struct ord* o = xmalloc(sizeof(*o) * n); int64_t i, k; int a;
	double mn[3] = { INFINITY, INFINITY, INFINITY }, mx[3] = { -INFINITY, -INFINITY, -INFINITY };
	memset(b, 0, sizeof(*b)); b->n = n; b->nb = (n + BLK - 1) / BLK;
	for (i = 0; i < n; i++) for (a = 0; a < 3; a++) {
		const double c = lo[i][a] + hi[i][a];
		if (c < mn[a]) mn[a] = c; if (c > mx[a]) mx[a] = c;
	}
	for (i = 0; i < n; i++) {
		o[i].k = 0; o[i].i = (int32_t)i;
		for (a = 0; a < 3; a++) {
			const double s = mx[a] - mn[a], c = s > 0 ? (lo[i][a] + hi[i][a] - mn[a]) / s * 1023.0 : 0.0;
			const uint32_t q = c >= 0 && c <= 1023 ? (uint32_t)c : 0; int z;
			for (z = 0; z < 10; z++) o[i].k |= (uint64_t)(q >> z & 1) << (z * 3 + a);
		}
	}
	qsort(o, n, sizeof(*o), ord_cmp);
	b->id = keep(sizeof(int32_t) * (n + 1)); b->lo = keep(sizeof(*b->lo) * (n + 1)); b->hi = keep(sizeof(*b->hi) * (n + 1));
	b->blo = keep(sizeof(*b->blo) * (b->nb + 1)); b->bhi = keep(sizeof(*b->bhi) * (b->nb + 1));
	for (i = 0; i < n; i++) { b->id[i] = o[i].i; memcpy(b->lo[i], lo[o[i].i], 24); memcpy(b->hi[i], hi[o[i].i], 24); }
	for (k = 0; k < b->nb; k++) {
		memcpy(b->blo[k], b->lo[k * BLK], 24); memcpy(b->bhi[k], b->hi[k * BLK], 24);
		for (i = k * BLK + 1; i < n && i < (k + 1) * BLK; i++) for (a = 0; a < 3; a++) {
			if (b->lo[i][a] < b->blo[k][a]) b->blo[k][a] = b->lo[i][a];
			if (b->hi[i][a] > b->bhi[k][a]) b->bhi[k][a] = b->hi[i][a];
		}
	}
	free(o);
	return b;
}

static int within(const double* lo, const double* hi, const double* mn, const double* mx)
{
	return lo[0] <= mx[0] && hi[0] >= mn[0] && lo[1] <= mx[1] && hi[1] >= mn[1] && lo[2] <= mx[2] && hi[2] >= mn[2];
}

/* triangles for lsw_hit */
API struct boxes* lsw_tris(const double (*t)[3][3], const double (*lo)[3], const double (*hi)[3], int64_t n)
{
	struct boxes* b = boxes_make(lo, hi, n); double (*s)[3][3] = keep(sizeof(*s) * (n + 1)); int64_t i;
	for (i = 0; i < n; i++) memcpy(s[i], t[b->id[i]], sizeof(*s));
	b->t = (const double (*)[3][3])s;
	return b;
}

/* contact_view.hit: which of the rays p + t dr, 0 < t <= len, meet a triangle (Moller-Trumbore) */
API void lsw_hit(const struct boxes* b, const double (*p)[3], int64_t np, const double* dr, double len, uint8_t* out)
{
	double mn[3], mx[3]; int64_t i, k, r, left = np; int a;
	memset(out, 0, np);
	if (!np) return;
	for (a = 0; a < 3; a++) {
		mn[a] = INFINITY; mx[a] = -INFINITY;
		for (r = 0; r < np; r++) {
			const double x = p[r][a], y = x + dr[a] * len;
			if (x < mn[a]) mn[a] = x; if (x > mx[a]) mx[a] = x;
			if (y < mn[a]) mn[a] = y; if (y > mx[a]) mx[a] = y;
		}
	}
	for (k = 0; k < b->nb; k++) {
		if (!within(b->blo[k], b->bhi[k], mn, mx)) continue;
		for (i = k * BLK; i < b->n && i < (k + 1) * BLK; i++) {
			const double (*t)[3] = b->t[i]; double e1[3], e2[3], h[3], d, f;
			if (!within(b->lo[i], b->hi[i], mn, mx)) continue;
			for (a = 0; a < 3; a++) { e1[a] = t[1][a] - t[0][a]; e2[a] = t[2][a] - t[0][a]; }
			h[0] = dr[1] * e2[2] - dr[2] * e2[1]; h[1] = dr[2] * e2[0] - dr[0] * e2[2]; h[2] = dr[0] * e2[1] - dr[1] * e2[0];
			d = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2];
			if (!(fabs(d) > 1e-12)) continue;
			f = 1.0 / d;
			for (r = 0; r < np; r++) {
				double s[3], q[3], u, v, x;
				if (out[r]) continue;
				s[0] = p[r][0] - t[0][0]; s[1] = p[r][1] - t[0][1]; s[2] = p[r][2] - t[0][2];
				u = f * (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]);
				if (!(u >= 0)) continue;
				q[0] = s[1] * e1[2] - s[2] * e1[1]; q[1] = s[2] * e1[0] - s[0] * e1[2]; q[2] = s[0] * e1[1] - s[1] * e1[0];
				v = f * (q[0] * dr[0] + q[1] * dr[1] + q[2] * dr[2]);
				if (!(v >= 0 && u + v <= 1)) continue;
				x = f * (q[0] * e2[0] + q[1] * e2[1] + q[2] * e2[2]);
				if (x > 0 && x <= len) { out[r] = 1; if (!--left) return; }
			}
		}
	}
}

/* moverank.Planner.close: a table of face groups, and which of them lie close to each group of g */
API struct boxes* lsw_table(const struct pg* const* g, int64_t n)
{
	double (*lo)[3] = xmalloc(sizeof(*lo) * n), (*hi)[3] = xmalloc(sizeof(*hi) * n); int64_t i; struct boxes* b;
	for (i = 0; i < n; i++) { memcpy(lo[i], g[i]->lo, 24); memcpy(hi[i], g[i]->hi, 24); }
	b = boxes_make((const double (*)[3])lo, (const double (*)[3])hi, n); free(lo); free(hi);
	b->g = keep(sizeof(*b->g) * (n + 1));
	for (i = 0; i < n; i++) b->g[i] = g[b->id[i]];
	return b;
}

struct near { int32_t e, i; double off; };
static int near_cmp(const void* a, const void* b)
{
	const struct near *x = a, *y = b;
	return x->e != y->e ? x->e - y->e : x->i - y->i;
}

/* -> how many; *out: (group of g, index in the table, how far its plane is from the group's face) in the order of both.
 * cover: only those not in the group's own plane that cover a common area (Planner.covers) */
API int64_t lsw_close(const struct boxes* b, const struct pg* const* g, int64_t ng, double reach, double par, int64_t cover, struct near** out)
{
	static struct near* buf; static int64_t cap;
	double mn[3], mx[3]; int64_t i, j, k, n = 0; int a;
	*out = NULL;
	if (!b->n || !ng) return 0;
	for (a = 0; a < 3; a++) {
		mn[a] = g[0]->lo[a]; mx[a] = g[0]->hi[a];
		for (j = 1; j < ng; j++) { if (g[j]->lo[a] < mn[a]) mn[a] = g[j]->lo[a]; if (g[j]->hi[a] > mx[a]) mx[a] = g[j]->hi[a]; }
		mn[a] -= reach; mx[a] += reach;
	}
	for (k = 0; k < b->nb; k++) {
		if (!within(b->blo[k], b->bhi[k], mn, mx)) continue;
		for (i = k * BLK; i < b->n && i < (k + 1) * BLK; i++) {
			const struct pg* f = b->g[i];
			if (!within(b->lo[i], b->hi[i], mn, mx)) continue;
			for (j = 0; j < ng; j++) {
				const struct pg* e = g[j];
				const double c[3] = { (e->lo[0] + e->hi[0]) / 2, (e->lo[1] + e->hi[1]) / 2, (e->lo[2] + e->hi[2]) / 2 };
				const double off = f->d - dot(f->n, c);
				if (!(fabs(off) <= reach && fabs(dot(f->n, e->n)) >= par) || !boxes_meet(e, f, main_axis(e->n))) continue;
				if (cover && !(fabs(off) > 5e-4 && shapes_overlap(e, f, main_axis(e->n)))) continue;
				if (n == cap) { cap = cap ? cap * 2 : 256; buf = realloc(buf, sizeof(*buf) * cap); if (!buf) abort(); }
				buf[n].e = (int32_t)j; buf[n].i = b->id[i]; buf[n].off = off; n++;
			}
		}
	}
	if (n > 1) qsort(buf, n, sizeof(*buf), near_cmp);
	*out = buf;
	return n;
}

/* ---------------------------------------------------------------- contact_view: can a contact be seen? */
static void norm3(double* a) { const double l = sqrt(dot(a, a)); a[0] /= l; a[1] /= l; a[2] /= l; }
static void cross3(const double* a, const double* b, double* r)
{
	r[0] = a[1] * b[2] - a[2] * b[1]; r[1] = a[2] * b[0] - a[0] * b[2]; r[2] = a[0] * b[1] - a[1] * b[0];
}

#define NW 18
static double view_w[NW][3];           /* where the samples lie in a triangle */

static void view_init(void)
{
	int i, j, k = 0;
	if (view_w[0][0]) return;
	for (i = 0; i < 5; i++) for (j = 0; j < 5 - i; j++, k++) { view_w[k][1] = (i + 1.0 / 3) / 5; view_w[k][2] = (j + 1.0 / 3) / 5; }
	view_w[k][1] = .02; view_w[k++][2] = .02; view_w[k][1] = .96; view_w[k++][2] = .02; view_w[k][1] = .02; view_w[k++][2] = .96;
	for (i = 0; i < NW; i++) view_w[i][0] = 1 - (view_w[i][1] + view_w[i][2]);
}

/* contact_view.points: samples of e's triangles that lie over f's and the reverse, on e's plane; at most 200. *out: malloc'ed */
static int64_t view_points(const struct pg* e, const struct pg* f, double (**out)[3])
{
	const int ax = main_axis(e->n), o0 = ax == 0 ? 1 : 0, o1 = ax == 2 ? 1 : 2; int64_t n = 0, cap = 256, i, j; int side, s, a;
	double (*S)[3] = xmalloc(sizeof(*S) * cap);
	view_init();
	for (side = 0; side < 2; side++) {
		const struct pg *A = side ? f : e, *B = side ? e : f;
		for (i = 0; i < A->nt; i++) for (s = 0; s < NW; s++) {
			const double (*t)[3] = A->t[i]; double p[3];
			for (a = 0; a < 3; a++) p[a] = view_w[s][0] * t[0][a] + view_w[s][1] * t[1][a] + view_w[s][2] * t[2][a];
			for (j = 0; j < B->nt; j++) {
				const double (*u)[3] = B->t[j]; double c[3]; int k;
				for (k = 0; k < 3; k++) {
					const double *x = u[k], *y = u[(k + 1) % 3];
					c[k] = (y[o0] - x[o0]) * (p[o1] - x[o1]) - (y[o1] - x[o1]) * (p[o0] - x[o0]);
				}
				if ((c[0] > 0 && c[1] > 0 && c[2] > 0) || (c[0] < 0 && c[1] < 0 && c[2] < 0)) break;
			}
			if (j == B->nt) continue;
			if (n == cap) { cap *= 2; S = realloc(S, sizeof(*S) * cap); if (!S) abort(); }
			memcpy(S[n++], p, sizeof(p));
		}
	}
	if (n > 200) {                     /* S[np.linspace(0, n - 1, 200).astype(int)] */
		const double step = (double)(n - 1) / 199;
		for (i = 0; i < 200; i++) memmove(S[i], S[i == 199 ? n - 1 : (int64_t)(i * step)], sizeof(*S));
		n = 200;
	}
	for (i = 0; i < n; i++) {
		const double d = dot(S[i], e->n) - e->d;
		for (a = 0; a < 3; a++) S[i][a] -= d * e->n[a];
	}
	*out = S;
	return n;
}

/* coverpatch.first: the triangle each ray p + t dr, 0 < t <= len, meets first (of equally near ones the first in the list; -1:
 * none) and its t (none: len) */
API void lsw_first(const struct boxes* b, const double (*p)[3], int64_t np, const double* dr, double len, int32_t* id, double* at)
{
	int64_t i, k, r; int a;
	for (r = 0; r < np; r++) {
		double mn[3], mx[3], best = INFINITY; int32_t x = -1;
		for (a = 0; a < 3; a++) {                 /* the ray's box, a hair larger: the end of a ray may lie on a triangle */
			const double y = p[r][a] + dr[a] * len;
			mn[a] = (p[r][a] < y ? p[r][a] : y) - 1e-9; mx[a] = (p[r][a] < y ? y : p[r][a]) + 1e-9;
		}
		for (k = 0; k < b->nb; k++) {
			if (!within(b->blo[k], b->bhi[k], mn, mx)) continue;
			for (i = k * BLK; i < b->n && i < (k + 1) * BLK; i++) {
				const double (*t)[3] = b->t[i]; double e1[3], e2[3], h[3], s[3], q[3], d, f, u, w, v;
				if (!within(b->lo[i], b->hi[i], mn, mx)) continue;
				for (a = 0; a < 3; a++) { e1[a] = t[1][a] - t[0][a]; e2[a] = t[2][a] - t[0][a]; s[a] = p[r][a] - t[0][a]; }
				h[0] = dr[1] * e2[2] - dr[2] * e2[1]; h[1] = dr[2] * e2[0] - dr[0] * e2[2]; h[2] = dr[0] * e2[1] - dr[1] * e2[0];
				d = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2];
				if (!(fabs(d) > 1e-12)) continue;
				f = 1.0 / d;
				u = f * (s[0] * h[0] + s[1] * h[1] + s[2] * h[2]);
				if (!(u >= 0)) continue;
				q[0] = s[1] * e1[2] - s[2] * e1[1]; q[1] = s[2] * e1[0] - s[0] * e1[2]; q[2] = s[0] * e1[1] - s[1] * e1[0];
				w = f * (q[0] * dr[0] + q[1] * dr[1] + q[2] * dr[2]);
				if (!(w >= 0 && u + w <= 1)) continue;
				v = f * (q[0] * e2[0] + q[1] * e2[1] + q[2] * e2[2]);
				if (v > 0 && v <= len && (v < best || (v == best && b->id[i] < x))) { best = v; x = b->id[i]; }
			}
		}
		id[r] = x; at[r] = x < 0 ? len : best;
	}
}

/* cos and sin of the 13 rays' tilt and turn, from Python: the C library's own differ from it in the last digit (0.61) */
static double view_trig[13][4];
API void lsw_trig(const double (*t)[4]) { memcpy(view_trig, t, sizeof(view_trig)); }

static void view_dirs(const double* n, double sg, double dirs[13][3])
{
	double a[3] = { 0, 0, 0 }, b[3], t[3]; int k = 0, i, q, x;
	for (i = 1; i < 3; i++) if (fabs(n[i]) < fabs(n[k])) k = i;
	t[0] = t[1] = t[2] = 0; t[k] = 1; cross3(n, t, a); norm3(a); cross3(n, a, b);
	for (q = 0; q < 13; q++) {
		const double* c = view_trig[q];
		for (x = 0; x < 3; x++) dirs[q][x] = sg * n[x] * c[0] + (a[x] * c[2] + b[x] * c[3]) * c[1];
	}
}

/* contact_view.points by itself; out: room for 200 */
API int64_t lsw_points(const struct pg* e, const struct pg* f, double (*out)[3])
{
	double (*S)[3]; const int64_t n = view_points(e, f, &S);
	memcpy(out, S, sizeof(*S) * n); free(S);
	return n;
}

/* keeps the rays of p that do not hit (p is packed); -> how many are left */
static int64_t rays_free(const struct boxes* b, double (*p)[3], int64_t n, const double* dr, double len, uint8_t* hit)
{
	int64_t i, k = 0;
	if (!b || !b->n || !n) return n;
	lsw_hit(b, (const double (*)[3])p, n, dr, len, hit);
	for (i = 0; i < n; i++) if (!hit[i]) { if (k != i) memcpy(p[k], p[i], sizeof(*p)); k++; }
	return k;
}

/* contact_view.seen: own, back, st: triangles (lsw_tris) of the two instances and of the scenery */
API int64_t lsw_seen(const struct pg* e, const struct pg* f, const struct boxes* own, const struct boxes* back, const struct boxes* st,
                     double lift, double ray, double far)
{
	double (*P)[3], (*S)[3], (*Q)[3]; const int64_t n = view_points(e, f, &P); int64_t i; int s, q, a, r = 0; uint8_t* hit;
	const int same = dot(e->n, f->n) > 0 ? 1 : -1;
	if (!n) { free(P); return 1; }                    /* a sliver no sample fell into: keep the rank */
	S = xmalloc(sizeof(*S) * n); Q = xmalloc(sizeof(*Q) * n); hit = xmalloc(n);
	for (s = 1; s >= -1 && !r; s -= 2) {
		const int face = f->facing * same * s >= 0; double dirs[13][3];
		view_dirs(e->n, s, dirs);
		for (i = 0; i < n; i++) for (a = 0; a < 3; a++) S[i][a] = P[i][a] + s * e->n[a] * lift;
		for (q = 0; q < 13 && !r; q++) {
			int64_t k = n;
			memcpy(Q, S, sizeof(*S) * n);
			k = rays_free(own, Q, k, dirs[q], ray, hit);
			k = rays_free(back, Q, k, dirs[q], ray, hit);
			k = rays_free(st, Q, k, dirs[q], ray, hit);
			if (k && (face || rays_free(st, Q, k, dirs[q], far, hit) < k)) r = 1;
		}
	}
	free(hit); free(Q); free(S); free(P);
	return r;
}

/* moverank.Planner.open_side */
API int64_t lsw_open_side(const struct pg* e, const struct pg* below, int64_t sg, const struct boxes* st, double lift, double ray)
{
	double (*S)[3], (*Q)[3], dirs[13][3]; const int64_t n = view_points(e, below, &S); int64_t i; int q, a, r = 0; uint8_t* hit;
	if (!n) { free(S); return 0; }
	Q = xmalloc(sizeof(*Q) * n); hit = xmalloc(n);
	view_dirs(e->n, (double)sg, dirs);
	for (i = 0; i < n; i++) for (a = 0; a < 3; a++) S[i][a] += sg * e->n[a] * lift;
	for (q = 0; q < 13 && !r; q++) {
		memcpy(Q, S, sizeof(*S) * n);
		r = rays_free(st, Q, n, dirs[q], ray, hit) > 0;
	}
	free(hit); free(Q); free(S);
	return r;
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
