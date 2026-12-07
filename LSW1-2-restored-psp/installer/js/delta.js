/* LSWD delta apply (format in tools/delta.py).  COPY ranges come from the user's own source file. */
(function (g) {
  'use strict';
  function b64(s) {
    if (typeof atob === 'function') {
      var bin = atob(s), out = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
      return out;
    }
    return new Uint8Array(Buffer.from(s, 'base64'));
  }
  function apply(src, d) {
    if (d[0] !== 0x4c || d[1] !== 0x53 || d[2] !== 0x57 || d[3] !== 0x44 || d[4] !== 1) throw new Error('not an LSWD v1 delta');
    var p = 5;
    function vi() { var n = 0, mul = 1, b; do { b = d[p++]; n += (b & 0x7f) * mul; mul *= 128; } while (b & 0x80); return n; }
    var size = vi(), out = new Uint8Array(size), o = 0;
    for (;;) {
      var op = d[p++];
      if (op === 0) break;
      if (op === 1) {
        var off = vi(), len = vi();
        if (off + len > src.length || o + len > size) throw new Error('delta copy out of range');
        out.set(src.subarray(off, off + len), o); o += len;
      } else if (op === 2) {
        var n = vi();
        if (o + n > size) throw new Error('delta add out of range');
        out.set(d.subarray(p, p + n), o); o += n; p += n;
      } else throw new Error('bad delta op ' + op);
    }
    if (o !== size) throw new Error('delta size mismatch');
    return out;
  }
  var L = g.LSW2 = g.LSW2 || {};
  L.b64 = b64;
  L.applyDelta = apply;
})(typeof window !== 'undefined' ? window : globalThis);
