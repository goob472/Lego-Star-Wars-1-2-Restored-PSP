/*
 * The hot loops of gha.c, written with the compiler's vector types so that each sum still adds the same products in the same
 * order as the plain loops: the results are the same to the last bit. gha.c includes this file once per instruction set,
 * with GHA_K(name) (the function's name) and GHA_TGT (its target attribute) defined.
 */

/* W: per sample and group of 4 tones the sine, dF/dw and dF/dphase factors (4 doubles each) */
GHA_TGT static void GHA_K(tile)(const gha_v4d* wi, const gha_v4d* wj, size_t stride, size_t sz, gha_v4d acc[3][4])
{
	gha_v4d a00 = {0}, a01 = {0}, a02 = {0}, a03 = {0};
	gha_v4d a10 = {0}, a11 = {0}, a12 = {0}, a13 = {0};
	gha_v4d a20 = {0}, a21 = {0}, a22 = {0}, a23 = {0};
	size_t n;
	for (n = 0; n < sz; n++, wi += stride, wj += stride) {
		const double* r = (const double*)wi;
		const gha_v4d q0 = wj[0], q1 = wj[1], q2 = wj[2];
		a00 += r[0] * q0; a01 += r[1] * q0; a02 += r[2] * q0; a03 += r[3] * q0;
		a10 += r[4] * q1; a11 += r[5] * q1; a12 += r[6] * q1; a13 += r[7] * q1;
		a20 += r[8] * q2; a21 += r[9] * q2; a22 += r[10] * q2; a23 += r[11] * q2;
	}
	acc[0][0] = a00; acc[0][1] = a01; acc[0][2] = a02; acc[0][3] = a03;
	acc[1][0] = a10; acc[1][1] = a11; acc[1][2] = a12; acc[1][3] = a13;
	acc[2][0] = a20; acc[2][1] = a21; acc[2][2] = a22; acc[2][3] = a23;
}

/* The same for one group with itself: the pairs (0,1) (1,2) (2,3) (3,0) in acc[.][0], (0,2) (1,3) in acc[.][1] */
GHA_TGT static void GHA_K(tile_own)(const gha_v4d* w, size_t stride, size_t sz, gha_v4d acc[3][2])
{
	gha_v4d a00 = {0}, a01 = {0}, a10 = {0}, a11 = {0}, a20 = {0}, a21 = {0};
	size_t n;
	for (n = 0; n < sz; n++, w += stride) {
		const gha_v4d q0 = w[0], q1 = w[1], q2 = w[2];
		a00 += q0 * __builtin_shufflevector(q0, q0, 1, 2, 3, 0); a01 += q0 * __builtin_shufflevector(q0, q0, 2, 3, 0, 1);
		a10 += q1 * __builtin_shufflevector(q1, q1, 1, 2, 3, 0); a11 += q1 * __builtin_shufflevector(q1, q1, 2, 3, 0, 1);
		a20 += q2 * __builtin_shufflevector(q2, q2, 1, 2, 3, 0); a21 += q2 * __builtin_shufflevector(q2, q2, 2, 3, 0, 1);
	}
	acc[0][0] = a00; acc[0][1] = a01;
	acc[1][0] = a10; acc[1][1] = a11;
	acc[2][0] = a20; acc[2][1] = a21;
}

/* sinf and cosf of omega * n + phase for n = 0 .. sz-1 (sz a multiple of 4) */
GHA_TGT static void GHA_K(sincos_line)(float omega, float phase, size_t sz, float* s, float* c)
{
	size_t n;
#ifdef GHA_MUSL_TRIG
	const float last = omega * (sz - 1) + phase;
	if (omega >= 0 && phase >= 0 && last < 1e6f) {        /* false for NaN too */
		gha_v4f nf = {0, 1, 2, 3};
		for (n = 0; n < sz; n += 4, nf += 4.0f) {
			const gha_v4f t = omega * nf + phase;
			const gha_v4d x = __builtin_convertvector(t, gha_v4d);
			const gha_v4d fr = x * GHA_INVPIO2 + GHA_TOINT;
			const gha_v4i ni = (gha_v4i)fr;                       /* its low bits: the quadrant */
			const gha_v4d fn = fr - GHA_TOINT;
			gha_v4d y;
			if (t[0] > GHA_9PIO4F) {                              /* the samples rise: so are the other three */
				y = x - fn * GHA_PIO2F_1 - fn * GHA_PIO2F_1T;
			} else {
				const gha_v4i far = (gha_v4i)(x > GHA_9PIO4F);
				const gha_v4d y1 = x - fn * GHA_PIO2;
				const gha_v4d y2 = x - fn * GHA_PIO2F_1 - fn * GHA_PIO2F_1T;
				y = (gha_v4d)(((gha_v4i)y2 & far) | ((gha_v4i)y1 & ~far));
			}
			const gha_v4d z = y * y, w = z * z, v = z * y;
			const gha_v4d sn = (y + v * (GHA_SF1 + z * GHA_SF2)) + v * w * (GHA_SF3 + z * GHA_SF4);
			const gha_v4d cs = ((1.0 + z * GHA_CF0) + w * GHA_CF1) + (w * z) * (GHA_CF2 + z * GHA_CF3);
			const gha_v4i odd = -(ni & 1);
			const gha_v4i rs = (((gha_v4i)cs & odd) | ((gha_v4i)sn & ~odd)) ^ ((ni & 2) << 62);
			const gha_v4i rc = (((gha_v4i)sn & odd) | ((gha_v4i)cs & ~odd)) ^ (((ni + 1) & 2) << 62);
			*(gha_v4fu*)(s + n) = __builtin_convertvector((gha_v4d)rs, gha_v4f);
			*(gha_v4fu*)(c + n) = __builtin_convertvector((gha_v4d)rc, gha_v4f);
		}
		return;
	}
#endif
	for (n = 0; n < sz; n++) {
		float t = omega * n + phase;
		s[n] = sinf(t);
		c[n] = cosf(t);
	}
}

/* sin(omega * i + phase), the product and sum in float and the sine in double, for i = 0 .. size-1 (a multiple of 4) */
GHA_TGT static void GHA_K(sine_line)(float* buf, size_t size, float omega, float phase)
{
	size_t i;
#ifdef GHA_MUSL_TRIG
	if (omega >= 0 && phase >= 0 && omega * (float)size + phase < 1e6f) {
		gha_v4f nf = {0, 1, 2, 3};
		for (i = 0; i < size; i += 4, nf += 4.0f) {
			const gha_v4f t = omega * nf + phase;
			const gha_v4d x = __builtin_convertvector(t, gha_v4d);
			const gha_v4d fr = x * GHA_INVPIO2 + GHA_TOINT;
			const gha_v4i ni = (gha_v4i)fr;
			const gha_v4d fn = fr - GHA_TOINT;
			const gha_v4i near0 = (gha_v4i)(x < GHA_PIO4D);
			const gha_v4d r = x - fn * GHA_PIO2D_1, w = fn * GHA_PIO2D_1T;
			const gha_v4d y0 = r - w, y1 = (r - y0) - w;
			const gha_v4d ay = (gha_v4d)((gha_v4i)y0 & 0x7fffffffffffffffLL);
			/* close to a multiple of pi/2 the library reduces in more steps, close to an odd multiple of pi/4 it may choose
			   the other quadrant: those samples are left to it */
			const gha_v4i odd_one = (gha_v4i)(ay < x * 0x1p-13) | (gha_v4i)(ay > 0.7853);
			const gha_v4d z = y0 * y0, zz = z * z, v = z * y0;
			const gha_v4d rr = GHA_S2 + z * (GHA_S3 + z * GHA_S4) + z * zz * (GHA_S5 + z * GHA_S6);
			const gha_v4d s0 = y0 + v * (GHA_S1 + z * rr);
			const gha_v4d s1 = y0 - ((z * (0.5 * y1 - v * rr) - y1) - v * GHA_S1);
			const gha_v4d sn = (gha_v4d)(((gha_v4i)s0 & near0) | ((gha_v4i)s1 & ~near0));
			const gha_v4d cr = z * (GHA_C1 + z * (GHA_C2 + z * GHA_C3)) + zz * zz * (GHA_C4 + z * (GHA_C5 + z * GHA_C6));
			const gha_v4d hz = 0.5 * z, cw = 1.0 - hz;
			const gha_v4d cs = cw + (((1.0 - cw) - hz) + (z * cr - y0 * y1));
			const gha_v4i odd = -(ni & 1);
			const gha_v4i rs = (((gha_v4i)cs & odd) | ((gha_v4i)sn & ~odd)) ^ ((ni & 2) << 62);
			*(gha_v4fu*)(buf + i) = __builtin_convertvector((gha_v4d)rs, gha_v4f);
			if (odd_one[0] | odd_one[1] | odd_one[2] | odd_one[3]) {
				int k;
				for (k = 0; k < 4; k++)
					if (odd_one[k]) buf[i + k] = sin(omega * (int)(i + k) + phase);
			}
		}
		return;
	}
#endif
	for (i = 0; i < size; i++) {
		buf[i] = sin(omega * (int)i + phase);
	}
}

/*
 * The sums of one Newton step. In: the residual tmp (pcm at the start), the tones. Out: the three symmetric blocks a[b][i][j]
 * (upper half; the diagonal of blocks 1 and 2 separately in dg) and the right side rhs[b][i], all before the factor 2.
 */
GHA_TGT static void GHA_K(step_sums)(struct gha_fast_buf* f, const float* pcm, const struct gha_info* info, size_t dim, size_t sz)
{
	const size_t groups = (dim + 3) / 4, stride = groups * 3;
	size_t k, n, g, h, i, j;
	float* restrict tmp = f->tmp;

	memcpy(tmp, pcm, sz * sizeof(float));
	for (k = 0; k < dim; k++) {
		const float mag = info[k].magnitude;
		const float* restrict s = f->s[k];
		GHA_K(sincos_line)(info[k].frequency, info[k].phase, sz, f->s[k], f->c[k]);
		for (n = 0; n < sz; n++)
			tmp[n] -= mag * s[n];
	}
	for (; k < groups * 4; k++) {
		memset(f->s[k], 0, sz * sizeof(float));
		memset(f->c[k], 0, sz * sizeof(float));
	}

	for (g = 0; g < groups; g++) {
		const float (*sg)[GHA_FAST_SZ] = (const float (*)[GHA_FAST_SZ])f->s + g * 4;
		const float (*cg)[GHA_FAST_SZ] = (const float (*)[GHA_FAST_SZ])f->c + g * 4;
		gha_v4d A = {0}, r0 = {0}, r1 = {0}, r2 = {0}, d0 = {0}, d1 = {0}, d2 = {0};
		gha_v4d* w = f->w + g * 3;
		for (k = 0; k < 4 && g * 4 + k < dim; k++) A[k] = info[g * 4 + k].magnitude;
		{
			const gha_v4d negA = -A;
			for (n = 0; n < sz; n += 4) {
				const gha_v4f s0 = *(const gha_v4f*)(sg[0] + n), s1 = *(const gha_v4f*)(sg[1] + n);
				const gha_v4f s2 = *(const gha_v4f*)(sg[2] + n), s3 = *(const gha_v4f*)(sg[3] + n);
				const gha_v4f c0 = *(const gha_v4f*)(cg[0] + n), c1 = *(const gha_v4f*)(cg[1] + n);
				const gha_v4f c2 = *(const gha_v4f*)(cg[2] + n), c3 = *(const gha_v4f*)(cg[3] + n);
				const gha_v4f sa = __builtin_shufflevector(s0, s1, 0, 4, 1, 5), sb = __builtin_shufflevector(s2, s3, 0, 4, 1, 5);
				const gha_v4f sc = __builtin_shufflevector(s0, s1, 2, 6, 3, 7), sd_ = __builtin_shufflevector(s2, s3, 2, 6, 3, 7);
				const gha_v4f ca = __builtin_shufflevector(c0, c1, 0, 4, 1, 5), cb = __builtin_shufflevector(c2, c3, 0, 4, 1, 5);
				const gha_v4f cc = __builtin_shufflevector(c0, c1, 2, 6, 3, 7), cd_ = __builtin_shufflevector(c2, c3, 2, 6, 3, 7);
				const gha_v4f S[4] = { __builtin_shufflevector(sa, sb, 0, 1, 4, 5), __builtin_shufflevector(sa, sb, 2, 3, 6, 7),
				                       __builtin_shufflevector(sc, sd_, 0, 1, 4, 5), __builtin_shufflevector(sc, sd_, 2, 3, 6, 7) };
				const gha_v4f C[4] = { __builtin_shufflevector(ca, cb, 0, 1, 4, 5), __builtin_shufflevector(ca, cb, 2, 3, 6, 7),
				                       __builtin_shufflevector(cc, cd_, 0, 1, 4, 5), __builtin_shufflevector(cc, cd_, 2, 3, 6, 7) };
				int q;
				#pragma clang loop unroll(full)
				for (q = 0; q < 4; q++, w += stride) {
					const double nd = (double)(n + q);
					const gha_v4d s = __builtin_convertvector(S[q], gha_v4d), c = __builtin_convertvector(C[q], gha_v4d);
					const gha_v4d bw = negA * nd * c, bp = negA * c;
					const gha_v4d bww = A * nd * nd * s;
					const gha_v4f bpp = __builtin_convertvector(A * s, gha_v4f);
					const float tf = tmp[n + q];
					w[0] = s; w[1] = bw; w[2] = bp;
					r0 += __builtin_convertvector(tf * -S[q], gha_v4d);
					r1 += __builtin_convertvector(tf * __builtin_convertvector(bw, gha_v4f), gha_v4d);
					r2 += __builtin_convertvector(tf * __builtin_convertvector(bp, gha_v4f), gha_v4d);
					d0 += s * s;
					d1 += (double)tf * bww + bw * bw;
					d2 += __builtin_convertvector(tf * bpp, gha_v4d) + bp * bp;
				}
			}
		}
		for (k = 0; k < 4; k++) {
			i = g * 4 + k;
			f->rhs[0][i] = r0[k]; f->rhs[1][i] = r1[k]; f->rhs[2][i] = r2[k];
			f->dg[0][i] = d0[k]; f->dg[1][i] = d1[k]; f->dg[2][i] = d2[k];
		}
	}

	if (dim > 1) {
		for (g = 0; g < groups; g++) {
			gha_v4d own[3][2];
			GHA_K(tile_own)(f->w + g * 3, stride, sz, own);
			for (k = 0; k < 3; k++) {
				double (*a)[GHA_FAST_DIM + 4] = f->a[k] + g * 4;
				for (i = 0; i < 4; i++) {
					j = (i + 1) & 3;
					a[i][g * 4 + j] = a[j][g * 4 + i] = own[k][0][i];
				}
				a[0][g * 4 + 2] = a[2][g * 4 + 0] = own[k][1][0];
				a[1][g * 4 + 3] = a[3][g * 4 + 1] = own[k][1][1];
			}
			for (h = g + 1; h < groups; h++) {
				gha_v4d acc[3][4];
				GHA_K(tile)(f->w + g * 3, f->w + h * 3, stride, sz, acc);
				for (k = 0; k < 3; k++)
					for (i = 0; i < 4; i++)
						for (j = 0; j < 4; j++) {
							f->a[k][g * 4 + i][h * 4 + j] = acc[k][i][j];
							f->a[k][h * 4 + j][g * 4 + i] = acc[k][i][j];
						}
			}
		}
	}
	for (k = 0; k < 3; k++)
		for (i = 0; i < dim; i++)
			f->a[k][i][i] = f->dg[k][i];
}

/* sle_solve (sle.c) for one block: a[i][d] is the right side. Only the elements that are read again are computed. */
GHA_TGT static int GHA_K(solve_block)(double (*restrict a)[GHA_FAST_DIM + 4], int d, double* x)
{
	int i, j, k, index;
	const float eps = 0.00001;
	for (k = 0; k < d; k++) {
		double max = fabs(a[k][k]);
		index = k;
		for (i = k + 1; i < d; i++) {
			const double t = fabs(a[i][k]);
			if (t > max) {
				max = t;
				index = i;
			}
		}
		if (max < eps)
			return -1;
		if (index != k) {
			for (j = k; j <= d; j++) {
				const double t = a[k][j];
				a[k][j] = a[index][j];
				a[index][j] = t;
			}
		}
		{
			const double t = a[k][k];
			for (j = k + 1; j <= d; j++)
				a[k][j] /= t;
		}
		for (i = k + 1; i < d; i++) {
			const double t = a[i][k];
			if (fabs(t) < eps)
				continue;
			for (j = k + 1; j <= d; j++)
				a[i][j] = a[i][j] / t - a[k][j];
		}
	}
	for (k = d - 1; k >= 0; k--) {
		x[k] = a[k][d];
		for (i = 0; i < k; i++)
			a[i][d] -= a[i][k] * x[k];
	}
	return 0;
}
