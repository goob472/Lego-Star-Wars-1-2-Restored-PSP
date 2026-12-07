/* PS2 HD textures, built in the browser from the user's own PS2 and PSP discs.
 *
 * A line-by-line port of the HD thread's tools (work/hd_tex/tools: hd_tex.py append mode, hd_char.py, tst0.py,
 * nu20.py, build_hd.py, patch_pool.py, patch_lobby.py).  Its output must be byte-identical to the Python build, so:
 *   - numpy float32 arithmetic is reproduced exactly (Math.fround after every operation, numpy's pairwise sum for
 *     .mean(), first-minimum argmin);
 *   - every place where Python would raise (index out of range, short struct read, division by zero, bad reshape)
 *     throws here too, because build_hd.py keeps the original file when a scene or model raises.
 * No game data is stored here: everything is read from the user's discs at install time. */
(function (g) {
  'use strict';
  var L = g.LSW2 = g.LSW2 || {};
  var fr = Math.fround;
  var TOL = 24.0, LEVEL_MAX = 256, CHAR_MAX = 128;

  function PyErr(m) { var e = new Error(m); e.py = true; return e; }

  /* ---------- Python-like byte helpers ---------- */
  function u32(b, o) {
    if (o < 0 || o + 4 > b.length) throw PyErr('struct: read past end');
    return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0;
  }
  function i32(b, o) { return u32(b, o) | 0; }
  function put32(b, o, v) {
    if (o < 0 || o + 4 > b.length) throw PyErr('struct: write past end');
    b[o] = v & 255; b[o + 1] = (v >>> 8) & 255; b[o + 2] = (v >>> 16) & 255; b[o + 3] = (v >>> 24) & 255;
  }
  function putU(b, o, v) { if (v < 0 || v > 0xffffffff || v !== Math.floor(v)) throw PyErr('struct: I out of range'); put32(b, o, v); }
  function putI(b, o, v) { if (v < -0x80000000 || v > 0x7fffffff) throw PyErr('struct: i out of range'); put32(b, o, v); }
  function rec(b, o) {  // '<7I3i'
    var r = [];
    for (var k = 0; k < 10; k++) r.push(k < 7 ? u32(b, o + 4 * k) : i32(b, o + 4 * k));
    return r;
  }
  function putRec(b, o, r) { for (var k = 0; k < 10; k++) (k < 7 ? putU : putI)(b, o + 4 * k, r[k]); }
  function sl(b, a, e) {  // Python slice b[a:e]
    var n = b.length;
    if (a < 0) a = Math.max(0, n + a); if (e < 0) e = Math.max(0, n + e);
    a = Math.min(a, n); e = Math.min(e, n);
    return e > a ? b.subarray(a, e) : b.subarray(a, a);
  }
  function at(b, i) { if (i < 0) i += b.length; if (i < 0 || i >= b.length) throw PyErr('index out of range'); return b[i]; }
  function fdiv(a, b) { if (b === 0) throw PyErr('division by zero'); return Math.floor(a / b); }
  function pmod(a, b) { if (b === 0) throw PyErr('modulo by zero'); var m = a % b; return m && (m < 0) !== (b < 0) ? m + b : m; }
  function pad16(n) { return pmod(-n, 16); }

  /* growable byte buffer (bytearray) */
  function Buf(n) { this.b = new Uint8Array(Math.max(64, n || 0)); this.n = n || 0; }
  Buf.prototype.need = function (k) {
    if (this.n + k <= this.b.length) return;
    var c = this.b.length; while (c < this.n + k) c *= 2;
    var nb = new Uint8Array(c); nb.set(this.b.subarray(0, this.n)); this.b = nb;
  };
  Buf.prototype.push = function (u8) { this.need(u8.length); this.b.set(u8, this.n); this.n += u8.length; };
  Buf.prototype.zeros = function (k) { this.need(k); this.b.fill(0, this.n, this.n + k); this.n += k; };
  Buf.prototype.bytes = function () { return this.b.subarray(0, this.n); };

  /* ---------- nu20.py ---------- */
  function isAlnum(c) { return (c >= 48 && c <= 57) || (c >= 65 && c <= 90) || (c >= 97 && c <= 122); }
  function chunks(b) {
    if (!(b.length >= 4 && b[0] === 0x4e && b[1] === 0x55 && b[2] === 0x32 && b[3] === 0x30)) throw PyErr('not NU20');
    var out = [], p = 16;
    while (p + 8 <= b.length) {
      var ok = true, tag = '';
      for (var k = 0; k < 4; k++) { if (!isAlnum(b[p + k])) ok = false; tag += String.fromCharCode(b[p + k]); }
      var sz = u32(b, p + 4);
      if (!ok || sz < 8) break;
      out.push([tag, p, sz]); p += sz;
    }
    return out;
  }
  function replaceChunk(b, tag, nc) {
    var c = chunks(b).filter(function (x) { return x[0] === tag; });
    if (!c.length) throw PyErr('no chunk ' + tag);
    var p = c[0][1], s = c[0][2], tail = sl(b, p + s, b.length);
    var head = sl(b, 0, p), nb = new Uint8Array(head.length + nc.length + tail.length);
    nb.set(head, 0); nb.set(nc, head.length); nb.set(tail, head.length + nc.length);
    putI(nb, 4, -nb.length);
    return nb;
  }

  /* ---------- tst0.py ---------- */
  function csm1(i) { return (i & ~0x18) | ((i & 0x08) << 1) | ((i & 0x10) >> 1); }
  function parsePs2Tex(d) {
    var desc = sl(d, 0, 16), uploads = [], q = 16, trx = null;
    while (q + 16 <= d.length) {
      var lo0 = u32(d, q), lo1 = u32(d, q + 4), hi0 = u32(d, q + 8);
      var nloop = lo0 & 0x7fff, flg = (lo1 >>> 26) & 3, nreg = (lo1 >>> 28) & 0xf, eop = (lo0 >>> 15) & 1;
      if (flg === 0 && nreg === 1 && (hi0 & 0xf) === 0xe && nloop > 0 && nloop < 16 && eop) {
        for (var j = 0; j < nloop; j++) {
          var o = q + 16 + 16 * j;
          var v0 = u32(d, o), v1 = u32(d, o + 4), r0 = u32(d, o + 8), r1 = u32(d, o + 12);
          if (r0 === 0x52 && r1 === 0) trx = [v0 & 0xfff, v1 & 0xfff];
        }
        q += 16 + 16 * nloop; continue;
      }
      if (flg === 2 && nloop > 0 && trx) {
        var psm = uploads.length ? at(desc, 13) : 0;
        var bpp = psm === 0 ? 32 : psm === 0x13 ? 8 : psm === 0x14 ? 4 : 32;
        var n = Math.floor(trx[0] * trx[1] * bpp / 8);
        uploads.push([trx, sl(d, q + 16, q + 16 + n)]); q += 16 + ((n + 15) & ~15); trx = null; continue;
      }
      q += 16;
    }
    return uploads;
  }
  function decodePs2(ups) {
    if (ups.length < 2) return null;
    var cw = ups[0][0][0], chh = ups[0][0][1], cd = ups[0][1], w = ups[1][0][0], h = ups[1][0][1], pd = ups[1][1];
    var ncol = cw * chh, clut = [];
    for (var i = 0; i < ncol; i++) {
      var c = sl(cd, i * 4, i * 4 + 4);
      if (c.length !== 4) throw PyErr('clut entry short');
      clut.push([c[0], c[1], c[2], Math.min(255, c[3] * 2)]);
    }
    if (ncol === 256) { var c2 = []; for (i = 0; i < 256; i++) c2.push(clut[csm1(i)]); clut = c2; }
    var bpp = fdiv(pd.length * 8, w * h), idx;
    if (bpp === 4) { idx = new Array(w * h); for (i = 0; i < w * h; i++) idx[i] = (at(pd, i >> 1) >> (4 * (i & 1))) & 15; }
    else if (bpp === 8) idx = Array.prototype.slice.call(sl(pd, 0, w * h));
    else return null;
    return { w: w, h: h, bpp: bpp, idx: idx, clut: clut };
  }
  function parsePs2(chunk) {
    if (chunk.length < 16) throw PyErr('struct: short');
    var n = u32(chunk, 8), p = 16, out = [];
    for (var k = 0; k < n; k++) {
      var dsize = u32(chunk, p), padlen = u32(chunk, p + 4), start = p + 8 + padlen;
      out.push(parsePs2Tex(sl(chunk, start, start + dsize))); p = start + dsize;
    }
    return out;
  }
  function swizzle(data, stride, h) {
    var bw = Math.floor(stride / 16), rows = Math.ceil(h / 8) * 8, out = new Uint8Array(bw * 16 * rows), p = 0;
    for (var by = 0; by < h; by += 8)
      for (var bx = 0; bx < bw; bx++)
        for (var r = 0; r < 8; r++) {
          var y = by + r;
          if (y < h) out.set(sl(data, y * stride + bx * 16, y * stride + bx * 16 + 16), p);
          p += 16;   // a short source slice leaves zeros, like bytes(16) would not: guarded by callers (data is full)
        }
    return out;
  }

  /* ---------- numpy float32 helpers ---------- */
  function pwsum(a, s, n) {
    var i, res;
    if (n < 8) { res = 0; for (i = 0; i < n; i++) res = fr(res + a[s + i]); return res; }
    if (n <= 128) {
      var r = [a[s], a[s + 1], a[s + 2], a[s + 3], a[s + 4], a[s + 5], a[s + 6], a[s + 7]];
      for (i = 8; i < n - (n % 8); i += 8)
        for (var j = 0; j < 8; j++) r[j] = fr(r[j] + a[s + i + j]);
      res = fr(fr(fr(r[0] + r[1]) + fr(r[2] + r[3])) + fr(fr(r[4] + r[5]) + fr(r[6] + r[7])));
      for (; i < n; i++) res = fr(res + a[s + i]);
      return res;
    }
    var n2 = Math.floor(n / 2); n2 -= n2 % 8;
    return fr(pwsum(a, s, n2) + pwsum(a, s + n2, n - n2));
  }
  /* image = {h, w, a: Float32Array(h*w*4)} */
  function bshape(x, y) {  // numpy broadcasting of two 3-d shapes
    var o = [];
    for (var k = 0; k < 3; k++) {
      if (x[k] === y[k] || y[k] === 1) o.push(x[k]); else if (x[k] === 1) o.push(y[k]);
      else throw PyErr('operands could not be broadcast');
    }
    return o;
  }
  function diff(A, B) {
    var a = A.a, b = B.a, n, t;
    if (A.h === B.h && A.w === B.w) {
      n = a.length; t = new Float32Array(n);
      for (var i = 0; i < n; i++) t[i] = Math.abs(a[i] - b[i]);   // exact in float32: both are float32 values
    } else {
      var sa = [A.h, A.w, 4], sb = [B.h, B.w, 4], s = bshape(sa, sb); n = s[0] * s[1] * s[2]; t = new Float32Array(n);
      var q = 0;
      for (var y = 0; y < s[0]; y++) for (var x = 0; x < s[1]; x++) for (var c = 0; c < 4; c++) {
        var ia = ((sa[0] === 1 ? 0 : y) * sa[1] + (sa[1] === 1 ? 0 : x)) * 4 + c;
        var ib = ((sb[0] === 1 ? 0 : y) * sb[1] + (sb[1] === 1 ? 0 : x)) * 4 + c;
        t[q++] = Math.abs(a[ia] - b[ib]);
      }
    }
    if (!n) return NaN;   // numpy: mean of an empty array is nan (comparisons are false)
    return fr(pwsum(t, 0, n) / n);
  }

  /* ---------- hd_tex.py ---------- */
  function unswizzle(data, stride, h) {
    var bw = Math.floor(stride / 16), need = 0;
    for (var by = 0; by < h; by += 8) need += bw * 8 * 16;
    if (data.length >= need) {
      var out = new Uint8Array(stride * h), p = 0;
      for (by = 0; by < h; by += 8)
        for (var bx = 0; bx < bw; bx++)
          for (var r = 0; r < 8; r++) {
            var y = by + r;
            if (y < h) out.set(data.subarray(p, p + 16), y * stride + bx * 16);
            p += 16;
          }
      return out;
    }
    // short source: Python's bytearray slice assignment changes the length; emulate it exactly
    var o = Array.prototype.slice.call(new Uint8Array(stride * h)); p = 0;
    for (by = 0; by < h; by += 8)
      for (bx = 0; bx < bw; bx++)
        for (r = 0; r < 8; r++) {
          y = by + r;
          if (y < h) {
            var st = Math.min(y * stride + bx * 16, o.length), en = Math.min(y * stride + bx * 16 + 16, o.length);
            var src = Array.prototype.slice.call(sl(data, p, p + 16));
            Array.prototype.splice.apply(o, [st, en - st].concat(src));
          }
          p += 16;
        }
    return Uint8Array.from(o);
  }
  function pspRecords(ch) {   // hd_tex.psp_records (chunk-relative)
    var n = u32(ch, 8), out = [];
    for (var i = 0; i < n; i++) {
      var ra = 12 + i * 40, r = rec(ch, ra);
      out.push({ i: i, ra: ra, rec: r, hdr: ra + 28 + r[7], clut: ra + 36 + r[9] });
    }
    return out;
  }
  function pspPixels(ch, o, swz) {
    var bpp = o.rec[1], w = o.rec[4], h = o.rec[5];
    var stride = Math.max(16, Math.floor(w * bpp / 8));
    var raw = sl(ch, o.hdr + 16, o.hdr + 16 + stride * h);
    if (swz) {
      if (pmod(h, 8)) return null;
      raw = unswizzle(sl(ch, o.hdr + 16, o.hdr + 16 + stride * (Math.floor((h + 7) / 8) * 8)), stride, h);
    }
    var ncol = bpp === 4 ? 16 : 256, cl = [];
    for (var j = 0; j < ncol; j++) cl.push(sl(ch, o.clut + j * 4, o.clut + j * 4 + 4));
    if (!(w * h > 0)) return null;
    var a = new Float32Array(w * h * 4), q = 0;
    for (var y = 0; y < h; y++) {
      var row = sl(raw, y * stride, (y + 1) * stride);
      for (var x = 0; x < w; x++) {
        var c = cl[bpp === 4 ? (at(row, x >> 1) >> (4 * (x & 1))) & 15 : at(row, x)];
        if (c.length !== 4) throw PyErr('inhomogeneous palette entry');
        a[q++] = c[0]; a[q++] = c[1]; a[q++] = c[2]; a[q++] = c[3];
      }
    }
    return { h: h, w: w, a: a };
  }
  function pspimg(cache, ch, o) {
    if (!cache[o.i]) {
      var out = [];
      [false, true].forEach(function (s) { var px = pspPixels(ch, o, s); if (px) out.push(px); });
      cache[o.i] = out;
    }
    return cache[o.i];
  }
  function ps2Array(t) {
    if (!t.arr) {
      if (t.idx.length !== t.h * t.w) throw PyErr('cannot reshape');
      var a = new Float32Array(t.h * t.w * 4), cl = t.clut;
      for (var i = 0; i < t.idx.length; i++) {
        var c = cl[t.idx[i]]; if (!c) throw PyErr('index out of bounds');
        a[i * 4] = c[0]; a[i * 4 + 1] = c[1]; a[i * 4 + 2] = c[2]; a[i * 4 + 3] = c[3];
      }
      t.arr = { h: t.h, w: t.w, a: a };
    }
    return t.arr;
  }
  function scaled(t, f) {   // ps2_pixels_scaled: box filter by f (float32 mean over the f x f block)
    var src = ps2Array(t), h = fdiv(t.h, f), w = fdiv(t.w, f);
    if (h * f * w * f !== t.h * t.w) throw PyErr('cannot reshape');
    var a = new Float32Array(h * w * 4), ff = f * f, W = t.w;
    for (var y = 0; y < h; y++) for (var x = 0; x < w; x++) for (var c = 0; c < 4; c++) {
      var s = 0;
      for (var dy = 0; dy < f; dy++) for (var dx = 0; dx < f; dx++) s += src.a[((y * f + dy) * W + x * f + dx) * 4 + c];
      a[(y * w + x) * 4 + c] = fr(s / ff);   // integer sums are exact; one rounding, as numpy
    }
    return { h: h, w: w, a: a };
  }
  function shrink(t, f) {
    var A = scaled(t, f), cl = t.clut, nc = cl.length, n = A.h * A.w, idx = new Array(n);
    var C = new Float32Array(nc * 4);
    for (var k = 0; k < nc; k++) for (var c = 0; c < 4; c++) C[k * 4 + c] = cl[k][c];
    if (!nc && n) throw PyErr('attempt to get argmin of an empty sequence');
    for (var i = 0; i < n; i++) {
      var best = Infinity, bi = 0, p0 = A.a[i * 4], p1 = A.a[i * 4 + 1], p2 = A.a[i * 4 + 2], p3 = A.a[i * 4 + 3];
      for (k = 0; k < nc; k++) {
        var d0 = fr(p0 - C[k * 4]), d1 = fr(p1 - C[k * 4 + 1]), d2 = fr(p2 - C[k * 4 + 2]), d3 = fr(p3 - C[k * 4 + 3]);
        var s = fr(fr(fr(fr(d0 * d0) + fr(d1 * d1)) + fr(d2 * d2)) + fr(d3 * d3));
        if (s < best) { best = s; bi = k; }
      }
      idx[i] = bi;
    }
    return { w: A.w, h: A.h, bpp: t.bpp, idx: idx, clut: t.clut };
  }
  function rows(w, h, bpp, idx) {
    var stride = Math.max(16, Math.floor(w * bpp / 8)), pix = new Uint8Array(stride * h);
    for (var y = 0; y < h; y++) {
      var base = y * stride, r0 = y * w;
      if (bpp === 4) {
        for (var x = 0; x < w; x += 2) {
          var v = (at(idx, r0 + x) & 15) | (x + 1 < w ? (at(idx, r0 + x + 1) & 15) << 4 : 0);
          if (base + (x >> 1) >= base + stride) throw PyErr('row overflow');
          pix[base + (x >> 1)] = v;
        }
      } else {
        if (w > stride) throw PyErr('row overflow');
        for (x = 0; x < w; x++) { var vv = idx[r0 + x]; if (vv === undefined || vv > 255) throw PyErr('bytes() index'); pix[base + x] = vv; }
      }
    }
    return { pix: pix, stride: stride };
  }
  function encodeNew(t, mips) {
    var w = t.w, h = t.h, bpp = t.bpp, levels = [t];
    while (levels.length < Math.min(mips, 3) && (w >> levels.length) >= 8 && (h >> levels.length) >= 8) levels.push(shrink(levels[levels.length - 1], 2));
    var body = new Buf(16), offs = [];
    levels.forEach(function (lv) {
      offs.push(body.n);
      var rr = rows(lv.w, lv.h, bpp, lv.idx);
      body.push(swizzle(rr.pix, rr.stride, lv.h));   // always swizzled (hd_tex.ALWAYS_SWIZZLE)
    });
    var hdr = [16].concat(offs.slice(1).concat([0, 0, 0]).slice(0, 3));
    for (var k = 0; k < 4; k++) putU(body.b, k * 4, hdr[k]);
    var clutRel = body.n, ncol = bpp === 4 ? 16 : 256;
    for (k = 0; k < ncol; k++) { var c = k < t.clut.length ? t.clut[k] : [0, 0, 0, 0]; body.push(Uint8Array.from(c)); }
    return { body: body.bytes().slice(), clutRel: clutRel, nlev: levels.length };
  }
  function shapeOk(d, w, h) { return d.w > w && d.w * h === d.h * w && pmod(d.w, w) === 0; }
  function minDiff(ref, imgs) {
    if (!imgs.length) throw PyErr('min() arg is an empty sequence');
    var m = null;
    imgs.forEach(function (a) { var v = diff(ref, a); if (m === null || v < m) m = v; });
    return m;
  }

  /* hd_tex.build(psc, gsc, max_dim) in append mode: returns {out, n} (out === psc when nothing changed) */
  function buildScene(psc, gsc, maxDim) {
    var cl = chunks(psc), c = {}, gg = {};
    cl.forEach(function (x) { c[x[0]] = x; });
    if (!c.TST0) throw PyErr("KeyError 'TST0'");
    var tp = c.TST0[1], ts = c.TST0[2], ch = sl(psc, tp, tp + ts);
    chunks(gsc).forEach(function (x) { gg[x[0]] = x; });
    if (!gg.TST0) throw PyErr("KeyError 'TST0'");
    var G = parsePs2(sl(gsc, gg.TST0[1], gg.TST0[1] + gg.TST0[2])), P = pspRecords(ch), cache = {};
    var D = G.map(decodePs2), same = G.length === P.length, plan = [], used = {};
    P.forEach(function (o) {
      var i = o.i, tf = o.rec[0], w = o.rec[4], h = o.rec[5], d = same ? D[i] : null, tf45 = tf === 4 || tf === 5;
      if (d && tf45) {
        var keep = d.w > w && d.w * h === d.h * w && pmod(d.w, w) === 0 && minDiff(scaled(d, fdiv(d.w, w)), pspimg(cache, ch, o)) <= TOL;
        if (!keep) d = null;
      }
      if (!d) {
        d = null;
        if (tf45) {
          var cands = [];
          D.forEach(function (x, j) {
            if (x && !used[j] && x.w > w && x.w * h === x.h * w && pmod(x.w, w) === 0 && pmod(x.h, h) === 0) cands.push([Math.abs(j - i), j]);
          });
          cands.sort(function (p, q) { return p[0] - q[0] || p[1] - q[1]; });
          var best = null;
          for (var k = 0; k < cands.length && k < 400; k++) {
            var j = cands[k][1], ref = scaled(D[j], fdiv(D[j].w, w));
            var imgs = pspimg(cache, ch, o); if (!imgs.length) throw PyErr('min() arg is an empty sequence');
            var sc = null; imgs.forEach(function (px) { var v = diff(ref, px); if (sc === null || v < sc) sc = v; });
            if (best === null || sc < best[0]) best = [sc, j];
            if (sc < 3) break;
          }
          if (best && best[0] <= TOL) { d = D[best[1]]; used[best[1]] = 1; }
        }
      }
      var why = null;
      if (!tf45) why = 'direct';
      else if (d === null) why = 'none';
      else if (d.w <= w || d.w * h !== d.h * w || pmod(d.w, w)) why = 'shape';
      else if (Math.max(d.w, d.h) > maxDim) {
        var f = 1; while (Math.floor(Math.max(d.w, d.h) / f) > maxDim) f *= 2;
        if (Math.floor(d.w / f) <= w) why = 'over'; else d = shrink(d, f);
      }
      if (why === null) {
        var ref2 = scaled(d, fdiv(d.w, w)), im = pspimg(cache, ch, o), scores = [];
        for (var s = 0; s < 2; s++) if (s < im.length) scores.push([diff(ref2, im[s]), s]);
        if (!scores.length) throw PyErr('min() arg is an empty sequence');
        var b = scores[0]; scores.forEach(function (x) { if (x[0] < b[0]) b = x; });   // ties keep the first (False)
        if (b[0] > TOL || b[0] !== b[0]) why = 'differs';
      }
      plan.push(why ? [o, null] : [o, d]);
    });
    var n = plan.filter(function (x) { return x[1]; }).length;
    if (!n) return { out: psc, n: 0 };
    var out = ch.slice(), base = psc.length, tail = new Buf(0);
    tail.push(Uint8Array.from([0x48, 0x44, 0x54, 0x30, 0, 0, 0, 0]));   // 'HDT0'
    tail.zeros(pad16(base + tail.n));
    plan.forEach(function (x) {
      var o = x[0], d = x[1]; if (!d) return;
      var ra = tp + 12 + o.i * 40, hdr = base + tail.n, e = encodeNew(d, o.rec[6]);
      tail.push(e.body); tail.zeros(pad16(base + tail.n));
      var r = [d.bpp === 4 ? 4 : 5, d.bpp, 3, 1, d.w, d.h, e.nlev, 0, 0, 0], clut = hdr + e.clutRel;
      r[7] = hdr - (ra + 28); r[8] = hdr - (ra + 32); r[9] = clut - (ra + 36);
      putRec(out, 12 + o.i * 40, r);
    });
    var tb = tail.bytes(); putU(tb, 4, tb.length);
    var head = replaceChunk(psc, 'TST0', out), nb = new Uint8Array(head.length + tb.length);
    nb.set(head); nb.set(tb, head.length); putI(nb, 4, -nb.length);
    return { out: nb, n: n };
  }

  /* ---------- hd_char.py ---------- */
  function ps2CharTextures(gb) {
    var nTex = u32(gb, 8), tbl = u32(gb, 0xc), starts = [];
    for (var i = 0; i < nTex; i++) starts.push(u32(gb, tbl + 4 * i));
    var p = tbl + 4 * nTex, blocks = {}, nb = 0;
    while (nb < nTex && p + 8 <= gb.length) {
      var size = u32(gb, p), pad = u32(gb, p + 4), st = p + 8 + pad;
      if (size === 0 || size > gb.length) break;
      if (!(st in blocks)) nb++;
      blocks[st] = size; p = st + size;
    }
    var out = [];
    for (i = 0; i < nTex; i++) {
      st = starts[i];
      var sz = (st in blocks) ? blocks[st] : (i + 1 < nTex ? starts[i + 1] - st : 0x10000);
      try { out.push(decodePs2(parsePs2Tex(sl(gb, st, st + sz)))); } catch (e) { out.push(null); }
    }
    return out;
  }
  function buildChar(phg, ghg, maxDim) {
    var nTex = u32(phg, 8), tbl = u32(phg, 0xc), P = [];
    for (var i = 0; i < nTex; i++) {
      var ra = u32(phg, tbl + 4 * i), r = rec(phg, ra);
      P.push({ i: i, ra: ra, rec: r, hdr: ra + 28 + r[7], clut: ra + 36 + r[9] });
    }
    var D = ps2CharTextures(ghg), out = new Buf(0), n = 0, cache = {};
    out.push(phg);
    P.forEach(function (o) {
      var i = o.i, tf = o.rec[0], w = o.rec[4], h = o.rec[5], mips = o.rec[6];
      if (tf !== 4 && tf !== 5) return;
      var cands = (i < D.length ? [i] : []);
      for (var j = 0; j < D.length; j++) if (j !== i) cands.push(j);
      var pick = null;
      for (var k = 0; k < cands.length; k++) {
        var d = D[cands[k]];
        if (!d || d.w <= w || d.w * h !== d.h * w || pmod(d.w, w) || pmod(d.h, h)) continue;
        var ref = scaled(d, fdiv(d.w, w)), imgs = pspimg(cache, phg, o);
        if (!imgs.length) throw PyErr('min() arg is an empty sequence');
        var best = null;
        imgs.forEach(function (a, kk) { var v = diff(ref, a); if (best === null || v < best[0]) best = [v, kk === 1]; });
        if (best[0] <= TOL) { pick = d; break; }
      }
      if (!pick) return;
      d = pick;
      if (Math.max(d.w, d.h) > maxDim) {
        var f = 1; while (Math.floor(Math.max(d.w, d.h) / f) > maxDim) f *= 2;
        if (Math.floor(d.w / f) <= w) return;
        d = shrink(d, f);
      }
      var e = encodeNew(d, mips);
      out.zeros(pad16(out.n)); var hdr = out.n; out.push(e.body);
      putRec(out.b, o.ra, [d.bpp === 4 ? 4 : 5, d.bpp, 3, 1, d.w, d.h, e.nlev, hdr - (o.ra + 28), hdr - (o.ra + 32), hdr + e.clutRel - (o.ra + 36)]);
      n++;
    });
    if (n) {
      out.zeros(pad16(out.n));
      if (u32(phg, 0) === phg.length) putU(out.b, 0, out.n);
    }
    return { out: n ? out.bytes().slice() : phg, n: n, grow: out.n - phg.length };
  }

  /* ---------- build_hd.py ---------- */
  /* psp/ps2: {rd, arc} (ttdat-parsed archives).  mainRepl: {archive path: bytes} of the main mod.
     Returns {repl: {path: bytes} (main mod + HD, HD wins), ratio}. */
  async function build(psp, ps2, mainRepl, progress) {
    progress = progress || function () {};
    function index(arc) {   // lower-case path -> archive path, plain (uncompressed) entries only
      var m = {};
      Object.keys(arc.byPath).forEach(function (p) {
        var e = arc.ent[arc.byPath[p]];
        if (e[1] === e[2] && !e[3]) m[p.toLowerCase()] = p;
      });
      return m;
    }
    var P = index(psp.arc), Q = index(ps2.arc), own = {};
    Object.keys(mainRepl).forEach(function (p) { own[p.toLowerCase()] = p; });
    var scenes = [['stuff/things.psc', 'stuff/things.gsc', 256], ['stuff/ps2_bits.psc', 'stuff/ps2_bits.gsc', 256]];
    Object.keys(P).sort().forEach(function (lp) {
      if (!/^levels\//.test(lp) || !/\.psc$/.test(lp) || /^levels\/(titles|status)\//.test(lp)) return;
      var gp = lp.slice(0, -4) + '.gsc';
      if (Q[gp]) scenes.push([P[lp], Q[gp], LEVEL_MAX]);
    });
    var hd = {}, done = 0, chars = Object.keys(P).sort().filter(function (lp) { return /^chars\//.test(lp) && /\.phg$/.test(lp); });
    var total = scenes.length + chars.length;
    async function readPsp(p) { return L.ttdat.readEntry(psp.rd, psp.arc, p); }
    async function readPs2(p) { return L.ttdat.readEntry(ps2.rd, ps2.arc, p); }
    for (var s = 0; s < scenes.length; s++) {
      progress('Converting PS2 textures', done++, total, 'files');
      var pp = P[scenes[s][0].toLowerCase()], gpth = Q[scenes[s][1].toLowerCase()];
      if (!pp || !gpth) throw new Error('missing ' + scenes[s][0] + ' / ' + scenes[s][1]);
      var mine = own[pp.toLowerCase()], psc = mine ? mainRepl[mine] : await readPsp(pp), gsc = await readPs2(gpth), r;
      try { r = buildScene(psc, gsc, scenes[s][2]); } catch (e) { if (!e.py) throw e; continue; }
      if (r.n) hd[pp] = r.out;
      await new Promise(function (res) { setTimeout(res, 0); });
    }
    var baseB = 0, growB = 0;
    for (var c = 0; c < chars.length; c++) {
      progress('Converting PS2 textures', done++, total, 'files');
      var cp = P[chars[c]], phg = await readPsp(cp); baseB += phg.length;
      var gq = Q[chars[c].slice(0, -3) + 'ghg']; if (!gq) continue;
      var ghg = await readPs2(gq), rc;
      try { rc = buildChar(phg, ghg, CHAR_MAX); } catch (e) { if (!e.py) throw e; continue; }
      if (!rc.n) continue;
      hd[cp] = rc.out; growB += rc.grow;
      if (c % 8 === 0) await new Promise(function (res) { setTimeout(res, 0); });
    }
    progress('Converting PS2 textures', total, total, 'files');
    var repl = {}, lower = {};
    Object.keys(mainRepl).forEach(function (p) { repl[p] = mainRepl[p]; lower[p.toLowerCase()] = p; });
    Object.keys(hd).forEach(function (p) { var k = lower[p.toLowerCase()]; if (k) delete repl[k]; repl[p] = hd[p]; });
    return { repl: repl, ratio: (baseB + growB) / baseB, scenes: Object.keys(hd).length };
  }

  /* ---------- patch_pool.py + patch_lobby.py on a copy of the main EBOOT ---------- */
  var POOL_OFF = 0x25bfe4, POOL_STOCK = 0x559999;
  function patchEboot(eboot, ratio) {
    var d = eboot.slice();
    if (u32(d, POOL_OFF) !== POOL_STOCK) throw new Error('HD: unexpected character pool size in EBOOT');
    var r4 = parseFloat(ratio.toFixed(4));   // build_hd writes '%.4f', patch_pool reads it back
    putU(d, POOL_OFF, (Math.floor(POOL_STOCK * r4) + 15) & ~15);
    [['STARWARS', 'STARWHD0'], ['STARWDL2', 'STARHDL2']].forEach(function (sw) {
      var pat = sw[0] + '\0', hits = [];
      for (var i = 0; i + pat.length <= d.length; i++) {
        var ok = true;
        for (var k = 0; k < pat.length; k++) if (d[i + k] !== pat.charCodeAt(k)) { ok = false; break; }
        if (ok) hits.push(i);
      }
      if (hits.length !== 1) throw new Error('HD: lobby name ' + sw[0] + ' found ' + hits.length + ' times');
      for (k = 0; k < sw[1].length; k++) d[hits[0] + k] = sw[1].charCodeAt(k);
    });
    return d;
  }

  L.hd = { build: build, buildScene: buildScene, buildChar: buildChar, patchEboot: patchEboot };
})(typeof window !== 'undefined' ? window : globalThis);
