/* Host self test of ../l1trim.c (32-bit: pointers are stored in u32 exactly as on the PSP).
 *   zig cc -target x86-windows-gnu -O1 -msse2 -mfpmath=sse -o l1trim_host.exe l1trim_host.c      (run_selftest.sh)
 * T1 clipper: random camera-space triangles -> every output vertex inside the safe region, winding kept, attributes
 *    still the same affine function of the position, and the polygon covers exactly triangle ^ safe region (sampled).
 * T2 vertex layouts: sizes of the vertex types the engine's own table (0x34914) knows.
 * T3 end to end on a synthetic runtime scene (header, instance table, master records, BNDS, matrix blocks, meshes in
 *    the form the load handler leaves them) for vertex types 0x116 0x11e 0x122 0x19e 0x1a2: scan + fixup, then a small
 *    GE interpreter walks what the 0x82 record now calls and checks the list flow (our PRIM, then JUMP into the
 *    original list, its RET ends), every trim vertex inside guard band and in front of near, attributes, winding, and
 *    that every visible point of every triangle the GE model drops is covered by a trim triangle. Then a frame without
 *    trims (records restored), a frame in the other parity, the translucent part untouched, and a tiny budget. */
#define L1TRIM_HOST 1
#include "../l1trim.c"

static u32 rs = 12345;
static double rnd(void) { rs = rs * 1664525u + 1013904223u; return (rs >> 8) / 16777216.0; }
static double rr(double a, double b) { return a + (b - a) * rnd(); }
static int fails;
#define CHECK(c, ...) do { if (!(c)) { if (fails < 20) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); } fails++; } } while (0)

static void cross(const double *a, const double *b, double *o)
{ o[0] = a[1] * b[2] - a[2] * b[1]; o[1] = a[2] * b[0] - a[0] * b[2]; o[2] = a[0] * b[1] - a[1] * b[0]; }
static double dot(const double *a, const double *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

/* X inside convex polygon P[n] (normal N, |N| = 1), tolerance tol (length) */
static int inpoly(double (*P)[3], int n, const double *N, const double *X, double tol)
{
    int i, j;
    for (i = 0; i < n; i++) {
        double e[3], d[3], c[3], l;
        for (j = 0; j < 3; j++) { e[j] = P[(i + 1) % n][j] - P[i][j]; d[j] = X[j] - P[i][j]; }
        l = sqrt(dot(e, e));
        if (l < 1e-12) continue;
        cross(e, d, c);
        if (dot(c, N) / l < -tol) return 0;
    }
    return 1;
}

/* ---------------------------------------------------------------- T1 */
static void t1(void)
{
    int it, i, j, k, npoly = 0, nempty = 0, ninside = 0;
    static const double A[L1T_NA][4] = {
        { 1, 0, 0, 0 }, { 0, 1, 0, 0 }, { 0, 0, 1, 0 }, { 3, -2, 1, 100 }, { -1, 4, 2, 50 }, { 2, 1, 0, 128 },
        { 0, 3, -1, 100 }, { 1, 1, 1, 60 }, { 0, 0, 0, 255 }, { 0.5, 0, 0, 0 }, { 0, 0.5, 0, 0 }, { 0, 0, 0.5, 1 } };
    l1t_setproj(1.2152f, 2.1445f, 0.1f);
    for (it = 0; it < 40000; it++) {
        l1t_cv tri[3];
        const l1t_cv *p;
        double T[3][3], N[3], e1[3], e2[3], P[L1T_MAXP][3], PN[3], nl, sc = it % 3 == 0 ? 2.0 : it % 3 == 1 ? 12.0 : 60.0;
        int n;
        for (i = 0; i < 3; i++) {
            tri[i].c[0] = (float)rr(-sc, sc); tri[i].c[1] = (float)rr(-sc, sc); tri[i].c[2] = (float)rr(-sc * 0.3, sc);
            for (j = 0; j < 3; j++) T[i][j] = tri[i].c[j];
            for (k = 0; k < L1T_NA; k++) tri[i].a[k] = (float)(A[k][0] * T[i][0] + A[k][1] * T[i][1] + A[k][2] * T[i][2] + A[k][3]);
        }
        for (j = 0; j < 3; j++) { e1[j] = T[1][j] - T[0][j]; e2[j] = T[2][j] - T[0][j]; }
        cross(e1, e2, N); nl = sqrt(dot(N, N));
        if (nl < 1e-3 * sc * sc) continue;
        for (j = 0; j < 3; j++) N[j] /= nl;
        n = l1t_clip(tri, &p);
        CHECK(n == 0 || (n >= 3 && n <= 8), "T1 vertex count %d", n);
        if (n) {
            npoly++;
            PN[0] = PN[1] = PN[2] = 0;
            for (i = 0; i < n; i++) {
                double tol = 2e-4 * (1.0 + fabs(p[i].c[0]) + fabs(p[i].c[1]) + fabs(p[i].c[2]));
                for (j = 0; j < 3; j++) P[i][j] = p[i].c[j];
                for (k = 0; k < 5; k++) CHECK(l1t_pd(p[i].c, k) >= -tol * 8, "T1 it %d vertex %d outside plane %d: %g", it, i, k, l1t_pd(p[i].c, k));
                for (k = 0; k < L1T_NA; k++) {
                    double w = A[k][0] * P[i][0] + A[k][1] * P[i][1] + A[k][2] * P[i][2] + A[k][3];
                    CHECK(fabs(w - p[i].a[k]) <= 2e-3 * (1.0 + fabs(w)) + 1e-2, "T1 it %d attribute %d: %g != %g", it, k, p[i].a[k], w);
                }
            }
            for (i = 0; i < n; i++) {                   /* Newell normal */
                const double *a = P[i], *b = P[(i + 1) % n];
                PN[0] += (a[1] - b[1]) * (a[2] + b[2]); PN[1] += (a[2] - b[2]) * (a[0] + b[0]); PN[2] += (a[0] - b[0]) * (a[1] + b[1]);
            }
            if (sqrt(dot(PN, PN)) > 1e-4 * sc * sc) CHECK(dot(PN, N) > 0, "T1 it %d winding flipped", it);
        } else nempty++;
        for (i = 0; i < 24; i++) {                       /* coverage: sample the source triangle */
            double u = rnd(), v = rnd(), X[3], dmin = 1e30;
            float Xf[3];
            int in;
            if (u + v > 1) { u = 1 - u; v = 1 - v; }
            for (j = 0; j < 3; j++) { X[j] = T[0][j] + u * e1[j] + v * e2[j]; Xf[j] = (float)X[j]; }
            for (k = 0; k < 5; k++) {
                double d = l1t_pd(Xf, k) / (k ? sqrt(1.0 + (k < 3 ? l1t_sx * l1t_sx : l1t_sy * l1t_sy)) : 1.0);
                if (d < dmin) dmin = d;
            }
            if (fabs(dmin) < 2e-3 * (1 + sc)) continue;  /* too close to a plane to call */
            in = n ? inpoly(P, n, N, X, 1e-3 * (1 + sc)) : 0;
            if (dmin > 0) { ninside++; CHECK(in, "T1 it %d: safe point not covered (n %d)", it, n); }
            else CHECK(!n || !inpoly(P, n, N, X, -1e-3 * (1 + sc)), "T1 it %d: point outside the safe region covered", it);
        }
    }
    printf("T1 clipper: %d polygons, %d empty, %d safe sample points covered\n", npoly, nempty, ninside);
}

/* ---------------------------------------------------------------- T2 */
static void t2(void)
{
    static const u32 vt[] = { 0x102, 0x116, 0x11e, 0x122, 0x182, 0x19e, 0x1a2, 0x136, 0x1be, 0x19f, 0x11f };
    static const u32 sz[] = { 10, 12, 16, 14, 16, 20, 20, 16, 24, 24, 20 };   /* first 7: table in BOOT 0x34914 */
    u32 i;
    l1t_fmt f;
    for (i = 0; i < sizeof vt / sizeof *vt; i++)
        CHECK(l1t_layout(vt[i], &f) && f.size == sz[i], "T2 vtype %x size %d != %d", vt[i], f.size, sz[i]);
    CHECK(!l1t_layout(0x4322, &f) && !l1t_layout(0x1c302, &f) && !l1t_layout(0x916, &f) && !l1t_layout(0x800116, &f), "T2 skinned / indexed / through accepted");
    printf("T2 layouts: %d checked\n", (int)(sizeof vt / sizeof *vt));
}

/* ---------------------------------------------------------------- T3 synthetic scene */
#define NI 6
#define NX 8
#define NZ 8
#define QS 4.0
#define NORM 32443.0
static const u32 VT[NI] = { 0x116, 0x11e, 0x122, 0x19e, 0x1a2, 0x116 };
static const double TR[3] = { 1.0, 0.0, 2.0 };
static u8 *g_sc, *g_master, *g_pb[NI], *g_rec[NI];
static u32 *g_mesh[NI];
static double g_W[NI][4][3], g_V[4][3], g_p0 = 1.2152, g_p5 = 2.1445, g_zn = 0.1, g_zf = 500.0;

static void *al16(u32 n) { u8 *p = calloc(1, n + 80); return (void *)(((u32)p + 63) & ~63u); }
static void put_rec(u8 *r, u32 type, u32 cmd, u32 a)
{ r[0] = (u8)type; r[3] = 0x10; r[7] = (u8)cmd; r[2] = (u8)(a >> 24); r[4] = (u8)a; r[5] = (u8)(a >> 8); r[6] = (u8)(a >> 16); }

static void wattr(double x, double z, float *a, const l1t_fmt *f)
{
    a[3] = (float)(20000 + 600 * x); a[4] = (float)(20000 + 500 * z);
    if (f->cf == 7) { a[5] = (float)(128 + 6 * x); a[6] = (float)(128 + 5 * z); a[7] = 77; a[8] = 255; }
    else { a[5] = (float)(16 + 0.8 * x); a[6] = (float)(16 + 0.7 * z); a[7] = 9; a[8] = 1; }
    a[9] = 0; a[10] = 127; a[11] = 0;
}

static u32 *mk_mesh(int ii)
{
    l1t_fmt f;
    u32 vt = VT[ii], nv = NZ * 2 * (NX + 1), org, *L, k = 0, va;
    double cen[3] = { 0, -0.01 * ii, 0 }, half[3] = { 16, 1, 16 };
    u8 *blk, *v;
    int iz, ix, q, j;
    l1t_layout(vt, &f);
    org = (0x44 + nv * f.size + 3) & ~3u;
    blk = al16(org + 4 * (16 + 3 * NZ));
    *(u32 *)(blk + 0x1c) = 2;                             /* header flags: processed by the load handler */
    v = blk + 0x44;
    for (iz = 0; iz < NZ; iz++) for (ix = 0; ix <= NX; ix++) for (q = 0; q < 2; q++, v += f.size) {
        double p[3] = { -16 + QS * ix, cen[1], -16 + QS * (iz + q) };
        float a[L1T_NA];
        for (j = 0; j < 3; j++) a[j] = (float)(f.pf == 2 ? floor((p[j] - cen[j]) / half[j] * NORM + 0.5) : p[j]);
        wattr(p[0] + TR[0], p[2] + TR[2], a, &f);
        l1t_enc(v, &f, a);
    }
    for (j = 0; j < 3; j++) {                             /* world = S T(cen) INST, as gen_disp's matrix lists */
        double s = f.pf == 2 ? half[j] * 32768.0 / NORM : 1.0;
        int r;
        for (r = 0; r < 3; r++) g_W[ii][r][j] = r == j ? s : 0.0;
        g_W[ii][3][j] = (f.pf == 2 ? cen[j] : 0.0) + TR[j];
    }
    L = (u32 *)(blk + org);
    L[k++] = org;
    L[k++] = 0x48000000 | 0x3f8000; L[k++] = 0x49000000 | 0x3f8000; L[k++] = 0x4a000000; L[k++] = 0x4b000000;
    L[k++] = 0x12000000 | vt;
    L[k++] = 0; L[k++] = 0; L[k++] = 0;                   /* the dummy strip the load handler zeroes (0x34b80) */
    L[k++] = 0x1d000000;                                  /* pre: cull off */
    va = (u32)(blk + 0x44);
    for (iz = 0; iz < NZ; iz++, va += 2 * (NX + 1) * f.size) {
        L[k++] = 0x10000000 | (va >> 24) << 16; L[k++] = 0x01000000 | (va & 0xffffff); L[k++] = 0x04040000 | (2 * (NX + 1));
    }
    L[k++] = 0x1d000001;                                  /* post: cull on */
    L[k++] = 0x0b000000;
    return L;
}

static void set_view(const double *pos, const double *right, const double *up, const double *fwd)
{
    float *V = (float *)(*(u8 **)(g_sc + 0x80) + 0x110);
    int j;
    for (j = 0; j < 3; j++) {
        g_V[j][0] = right[j]; g_V[j][1] = up[j]; g_V[j][2] = fwd[j];
    }
    g_V[3][0] = -dot(pos, right); g_V[3][1] = -dot(pos, up); g_V[3][2] = -dot(pos, fwd);
    for (j = 0; j < 16; j++) V[j] = (j & 3) == 3 ? (j == 15 ? 1.0f : 0.0f) : (float)g_V[j >> 2][j & 3];
}

static void mk_scene(void)
{
    u8 *st = al16(0x1a0), *itab = al16(12 * NI), *t48 = al16(NI), **mats = al16(4 * 2);
    float *bn = al16(32 * NI);
    u32 *ma = al16(4 * NI), *ra = al16(4 * NI);
    int i, j;
    g_sc = al16(0x90); g_master = al16(8 * (2 + 2 * NI));
    mats[0] = al16(724); mats[1] = al16(724); *(u32 *)(mats[1] + 0x270) = 1;      /* 1: blended */
    put_rec(g_master, 0x87, 0, 0);
    for (i = 0; i < NI; i++) {
        float *W;
        g_mesh[i] = mk_mesh(i);
        g_pb[i] = al16(0x110); g_pb[i][0] = 1; g_pb[i][3] = 0x10;
        W = (float *)(g_pb[i] + 0x80);
        for (j = 0; j < 16; j++) W[j] = (j & 3) == 3 ? (j == 15 ? 1.0f : 0.0f) : (float)g_W[i][j >> 2][j & 3];
        put_rec(g_master + 8 * (1 + 2 * i), 0x83, 0x0a, (u32)g_pb[i]);
        g_rec[i] = g_master + 8 * (2 + 2 * i);
        put_rec(g_rec[i], 0x82, 0x0a, (u32)g_mesh[i]);
        ma[i] = i == NI - 1 ? 1 : 0; ra[i] = 2 + 2 * i;
        *(u32 *)(itab + 12 * i) = 1; *(u32 **)(itab + 12 * i + 4) = &ma[i]; *(u32 **)(itab + 12 * i + 8) = &ra[i];
        t48[i] = 5;
        bn[8 * i] = (float)TR[0]; bn[8 * i + 1] = (float)(-0.01 * i + TR[1]); bn[8 * i + 2] = (float)TR[2]; bn[8 * i + 3] = 23.0f;
        bn[8 * i + 4] = 16; bn[8 * i + 5] = 1; bn[8 * i + 6] = 16; bn[8 * i + 7] = 1;
    }
    put_rec(g_master + 8 * (1 + 2 * NI), 0x8e, 0, 0);
    *(u32 *)(g_sc + 4) = 2 + 2 * NI; *(u8 **)(g_sc + 8) = g_master; *(u32 *)(g_sc + 0x10) = NI; *(u8 **)(g_sc + 0x14) = itab;
    *(u32 *)(g_sc + 0x3c) = NI; *(float **)(g_sc + 0x44) = bn; *(u8 **)(g_sc + 0x48) = t48; *(u32 *)(g_sc + 0x4c) = 2;
    *(u8 ***)(g_sc + 0x50) = mats; *(u32 *)(g_sc + 0x74) = 4; *(u8 **)(g_sc + 0x80) = st;
    *(float *)(st + 0x150) = (float)g_p0; *(float *)(st + 0x154) = (float)g_p5;
    *(float *)(st + 0x158) = (float)((g_zf + g_zn) / (g_zf - g_zn)); *(float *)(st + 0x15c) = 1.0f;
    *(float *)(st + 0x160) = (float)(-2 * g_zn * g_zf / (g_zf - g_zn));
}

/* what the GE executes for one 0x82 record: triangles (camera space) of the scratch PRIMs and of the mesh PRIMs */
typedef struct { double c[3][3]; float a[3][L1T_NA]; int scratch; } gtri;
static gtri *g_t;
static int g_nt, g_flow;                                  /* flow: 1 = scratch PRIM seen, 2 = then original PRIMs */

static void ge_run(int ii, u32 start)
{
    u32 *pc = (u32 *)start, base = 0, va = 0, stack[8], sp = 0, n = 0, i, j, k;
    l1t_fmt f;
    int havef = 0;
    g_nt = 0; g_flow = 0;
    for (; n < 100000; n++) {
        u32 x = *pc++, c = x >> 24;
        if (c == 0x10) base = (x & 0xff0000) << 8;
        else if (c == 0x01) va = base | (x & 0xffffff);
        else if (c == 0x12) havef = l1t_layout(x & 0xffffff, &f);
        else if (c == 0x08) pc = (u32 *)(base | (x & 0xffffff));
        else if (c == 0x0a) { stack[sp++] = (u32)pc; pc = (u32 *)(base | (x & 0xffffff)); }
        else if (c == 0x0b) { if (!sp) return; pc = (u32 *)stack[--sp]; }
        else if (c == 0x04) {
            u32 type = (x >> 16) & 7, cnt = x & 0xffff;
            int scr = va >= (u32)l1t_vbuf && va < (u32)l1t_vbuf + sizeof l1t_vbuf;
            CHECK(havef, "T3 PRIM before VTYPE");
            if (scr) { CHECK(g_flow == 0 && type == 3 && cnt % 3 == 0, "T3 inst %d: scratch PRIM out of place", ii); g_flow = 1; }
            else if (g_flow == 1) g_flow = 2;
            for (i = 0; i < cnt; i++) {
                u32 t[3];
                if (type == 3) { if (i % 3 != 2) continue; t[0] = i - 2; t[1] = i - 1; t[2] = i; }
                else if (i < 2) continue;
                else if (type == 4) { t[0] = i - 2; t[1] = i - 1; t[2] = i; if (i & 1) { t[0] = i - 1; t[1] = i - 2; } }
                else { t[0] = 0; t[1] = i - 1; t[2] = i; }
                for (j = 0; j < 3; j++) {
                    float *a = g_t[g_nt].a[j];
                    double o[3], w[3], ps = f.pf == 2 ? 1 / 32768.0 : 1.0;
                    l1t_dec((u8 *)va + t[j] * f.size, &f, a);
                    for (k = 0; k < 3; k++) o[k] = a[k] * ps;
                    for (k = 0; k < 3; k++) w[k] = o[0] * g_W[ii][0][k] + o[1] * g_W[ii][1][k] + o[2] * g_W[ii][2][k] + g_W[ii][3][k];
                    for (k = 0; k < 3; k++) g_t[g_nt].c[j][k] = w[0] * g_V[0][k] + w[1] * g_V[1][k] + w[2] * g_V[2][k] + g_V[3][k];
                    a[0] = (float)w[0]; a[1] = (float)w[1]; a[2] = (float)w[2];      /* world position for the attribute check */
                }
                g_t[g_nt++].scratch = scr;
            }
            va += cnt * f.size;
        }
    }
    CHECK(0, "T3 inst %d: list does not end", ii);
}

static int ge_drops(const gtri *t)                        /* the GE model of the task */
{
    int j;
    for (j = 0; j < 3; j++) {
        double z = t->c[j][2];
        if (z > 0 && (fabs(240 * g_p0 * t->c[j][0] / z) > 2048 || fabs(136 * g_p5 * t->c[j][1] / z) > 2048)) return 1;
    }
    return 0;
}

static void frame(void) { u32 regs[68] = { 0 }; regs[4] = (u32)g_sc; l1trim_scene_pre(regs); l1trim_scene_post(regs); l1trim_fixup_post(regs); }

static void t3(void)
{
    static const double low[3] = { 0.3, 0.2, -2.05 }, high[3] = { 0, 60, 0 };
    static const double X[3] = { 1, 0, 0 }, Y[3] = { 0, 1, 0 }, Z[3] = { 0, 0, 1 }, D[3] = { 0, -1, 0 };
    int ii, i, j, k, ndrop = 0, nvis = 0, nunc = 0, ntrim = 0, pass;
    u32 s7, s8, par0;
    mk_scene();
    g_t = malloc(sizeof(gtri) * 4096);
    l1trim_on = 3; l1trim_budget = 100000; l1trim_radius = 8.0f;
    l1trim_fixup_post(0);
    for (pass = 0; pass < 2; pass++) {                    /* pass 1 = two frames later, the same parity buffers again */
        set_view(low, X, Y, Z);
        par0 = l1t_par;
        frame();
        CHECK(l1t_par == (par0 ^ 1), "T3 parity did not flip");
        CHECK(l1t_tgt(g_rec[NI - 1]) == (u32)g_mesh[NI - 1], "T3 blended part was retargeted");
        for (ii = 0; ii < NI - 1; ii++) {
            u32 L = l1t_tgt(g_rec[ii]), *lw = (u32 *)L;
            l1t_fmt f;
            int n0, nt0;
            l1t_layout(VT[ii], &f);
            CHECK((u32 *)L >= l1t_lbuf[par0] && (u32 *)L < l1t_lbuf[par0] + L1T_LWORDS, "T3 inst %d: record not in the parity %d list scratch", ii, par0);
            if (!l1t_mine(L)) continue;
            CHECK((lw[0] >> 24) == 0 && (lw[0] & 0xffffff) == L1T_HDR, "T3 inst %d: list word 0 %08x", ii, lw[0]);
            CHECK(*(u32 *)((u8 *)lw - (lw[0] & 0xffffff) + 0x1c) == 2 && *(u32 *)((u8 *)lw - (lw[0] & 0xffffff) + 4) == 0, "T3 inst %d: header copy", ii);
            ge_run(ii, (u32)g_mesh[ii]); n0 = g_nt;
            ge_run(ii, L);
            CHECK(g_flow == 2, "T3 inst %d: flow %d (want scratch PRIM, then the original list)", ii, g_flow);
            nt0 = 0;
            for (i = 0; i < g_nt; i++) if (g_t[i].scratch) nt0++;
            CHECK(g_nt - nt0 == n0 && nt0 > 0, "T3 inst %d: %d original triangles (want %d), %d trims", ii, g_nt - nt0, n0, nt0);
            ntrim += nt0;
            for (i = 0; i < g_nt; i++) {
                gtri *t = &g_t[i];
                double e1[3], e2[3], N[3], nl;
                if (t->scratch) {
                    float w[L1T_NA];
                    for (j = 0; j < 3; j++) {
                        double z = t->c[j][2];
                        CHECK(z >= g_zn - 0.002, "T3 inst %d: trim vertex z %g", ii, z);
                        CHECK(fabs(240 * g_p0 * t->c[j][0] / z) <= 1100 && fabs(136 * g_p5 * t->c[j][1] / z) <= 1100, "T3 inst %d: trim vertex at %g %g px",
                              ii, 240 * g_p0 * t->c[j][0] / z, 136 * g_p5 * t->c[j][1] / z);
                        wattr(t->a[j][0], t->a[j][2], w, &f);
                        CHECK(fabs(w[3] - t->a[j][3]) <= 2.0 && fabs(w[4] - t->a[j][4]) <= 2.0, "T3 inst %d: uv %g %g != %g %g", ii, t->a[j][3], t->a[j][4], w[3], w[4]);
                        for (k = 5; k < 9; k++) if (f.cf) CHECK(fabs(w[k] - t->a[j][k]) <= 1.01, "T3 inst %d: colour %d: %g != %g", ii, k - 5, t->a[j][k], w[k]);
                        if (f.nf) CHECK(t->a[j][9] == 0 && t->a[j][10] == 127 && t->a[j][11] == 0, "T3 inst %d: normal", ii);
                    }
                    for (j = 0; j < 3; j++) { e1[j] = t->c[1][j] - t->c[0][j]; e2[j] = t->c[2][j] - t->c[0][j]; }
                    cross(e1, e2, N);
                    if (sqrt(dot(N, N)) > 1e-4) CHECK(N[1] * (double)(ii >= 0) != 0, "T3 degenerate normal");
                    continue;
                }
                if (!ge_drops(t)) continue;
                ndrop++;
                for (j = 0; j < 3; j++) { e1[j] = t->c[1][j] - t->c[0][j]; e2[j] = t->c[2][j] - t->c[0][j]; }
                cross(e1, e2, N); nl = sqrt(dot(N, N));
                if (nl < 1e-9) continue;
                for (j = 0; j < 3; j++) N[j] /= nl;
                for (k = 0; k < 60; k++) {
                    double u = rnd(), v = rnd(), P[3];
                    int q, cov = 0;
                    if (u + v > 1) { u = 1 - u; v = 1 - v; }
                    for (j = 0; j < 3; j++) P[j] = t->c[0][j] + u * e1[j] + v * e2[j];
                    if (P[2] < g_zn * 1.02 || fabs(g_p0 * P[0] / P[2]) > 1 || fabs(g_p5 * P[1] / P[2]) > 1) continue;
                    nvis++;
                    for (q = 0; q < g_nt && !cov; q++) {
                        double TN[3], a1[3], a2[3];
                        if (!g_t[q].scratch) continue;
                        for (j = 0; j < 3; j++) { a1[j] = g_t[q].c[1][j] - g_t[q].c[0][j]; a2[j] = g_t[q].c[2][j] - g_t[q].c[0][j]; }
                        cross(a1, a2, TN); nl = sqrt(dot(TN, TN));
                        if (nl < 1e-12) continue;
                        CHECK(dot(TN, N) > 0, "T3 inst %d: trim winding differs from its mesh", ii);
                        for (j = 0; j < 3; j++) TN[j] /= nl;
                        cov = inpoly(g_t[q].c, 3, TN, P, 2e-3);
                    }
                    if (!cov) nunc++;
                }
            }
        }
        CHECK(nunc == 0, "T3: %d of %d visible points of dropped triangles not covered", nunc, nvis);
        /* a frame without trims: records back */
        s7 = l1trim_stat[7]; s8 = l1trim_stat[8];
        set_view(high, X, Z, D);
        frame();
        for (ii = 0; ii < NI; ii++) CHECK(l1t_tgt(g_rec[ii]) == (u32)g_mesh[ii], "T3 inst %d: record not restored", ii);
        CHECK(l1trim_stat[7] == s7 && l1trim_stat[8] == s8 + NI - 1, "T3 restore counters %u %u", l1trim_stat[7] - s7, l1trim_stat[8] - s8);
        if (pass == 0) frame();                           /* odd number of frames: next pass uses the other parity */
    }
    CHECK(ndrop > 0 && nvis > 100, "T3 scene has no dropped visible triangles (%d, %d)", ndrop, nvis);
    printf("T3 scene: %d dropped triangles seen, %d visible sample points on them, %d uncovered, %d trim triangles\n", ndrop, nvis, nunc, ntrim);
    /* consecutive low frames: retargeted records are rescanned through the live table */
    set_view(low, X, Y, Z);
    frame(); s7 = l1trim_stat[7]; frame();
    CHECK(l1trim_stat[7] == s7 + NI - 1, "T3 second consecutive frame retargeted %u records", l1trim_stat[7] - s7);
    for (ii = 0; ii < NI - 1; ii++) { ge_run(ii, l1t_tgt(g_rec[ii])); CHECK(g_flow == 2, "T3 inst %d: consecutive frame flow %d", ii, g_flow); }
    /* budget */
    l1trim_budget = 100; s7 = l1trim_stat[9];
    frame(); frame();
    CHECK(l1trim_stat[9] > s7, "T3 budget counter");
    for (ii = 0; ii < NI; ii++) { u32 a = l1t_tgt(g_rec[ii]); CHECK(a == (u32)g_mesh[ii] || l1t_mine(a), "T3 budget: record %d", ii); }
    /* disabled: everything goes back */
    l1trim_on = 0; frame();
    for (ii = 0; ii < NI; ii++) CHECK(l1t_tgt(g_rec[ii]) == (u32)g_mesh[ii], "T3 disabled: record %d not restored", ii);
    printf("T3 stat:");
    for (i = 0; i < 16; i++) printf(" %u", l1trim_stat[i]);
    printf("\n");
}

int main(void)
{
    t1(); t2(); t3();
    printf(fails ? "SELFTEST FAILED: %d checks\n" : "SELFTEST OK\n", fails);
    return fails ? 1 : 0;
}
