/* TT Games .DAT archive (pspdat.dat) reader and in-place replace writer: a port of tools/ttdat.py `replace`,
 * byte-for-byte the same result.  IO objects: reader {size, read(off, len) -> Promise<Uint8Array>},
 * writer {write(pos, u8) -> Promise, truncate(n) -> Promise}. */
(function (g) {
  'use strict';
  var ALIGN = 0x800;
  function up(x) { return Math.ceil(x / ALIGN) * ALIGN; }
  function u32(b, o) { return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0; }
  function i16(b, o) { var v = b[o] | (b[o + 1] << 8); return v & 0x8000 ? v - 0x10000 : v; }
  function i32(b, o) { return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24); }
  function put32(b, o, v) { b[o] = v & 255; b[o + 1] = (v >>> 8) & 255; b[o + 2] = (v >>> 16) & 255; b[o + 3] = (v >>> 24) & 255; }

  async function parse(reader) {
    var toc = u32(await reader.read(0, 4), 0);
    var t = await reader.read(toc, reader.size - toc);
    var n = u32(t, 4), p = 8 + n * 16;
    var ent = [];
    for (var i = 0; i < n; i++) ent.push([u32(t, 8 + i * 16), u32(t, 12 + i * 16), u32(t, 16 + i * 16), u32(t, 20 + i * 16)]);
    var nn = u32(t, p); p += 4;
    var nodes = [];
    for (i = 0; i < nn; i++) nodes.push([i16(t, p + i * 8), i16(t, p + i * 8 + 2), i32(t, p + i * 8 + 4)]);
    p += nn * 8;
    var sz = u32(t, p), names = t.subarray(p + 4, p + 4 + sz);
    function nm(o) { var e = o; while (names[e]) e++; var s = ''; for (var k = o; k < e; k++) s += String.fromCharCode(names[k]); return s; }
    var byPath = {}, stack = [];
    for (i = 0; i < nn; i++) {
      var a = nodes[i][0];
      while (stack.length && i > stack[stack.length - 1][0]) stack.pop();
      var name = nm(nodes[i][2]);
      if (i === 0) { stack.push([a, '']); continue; }
      if (a > 0) stack.push([a, name]);
      else {
        var parts = [];
        for (var s = 0; s < stack.length; s++) if (stack[s][1]) parts.push(stack[s][1]);
        parts.push(name);
        byPath[parts.join('/')] = -a;
      }
    }
    return { toc: toc, t: t, n: n, ent: ent, byPath: byPath };
  }

  async function readEntry(reader, arc, path) {
    var i = arc.byPath[path];
    if (i === undefined) throw new Error('not in archive: ' + path);
    var e = arc.ent[i];
    return reader.read(e[0], e[1]);
  }

  /* Copy the archive to `writer` and replace entries.  repl: {path: Uint8Array}.  Returns the new size. */
  async function replace(reader, writer, repl, progress) {
    var arc = await parse(reader);
    var toc = arc.toc, t = new Uint8Array(arc.t), ent = arc.ent.map(function (e) { return e.slice(); });
    var list = Object.keys(repl).map(function (p) {
      if (!(p in arc.byPath)) throw new Error('not in archive: ' + p);
      return [arc.byPath[p], p];
    }).sort(function (x, y) { return x[0] - y[0]; });
    var offSet = {};
    ent.forEach(function (e) { offSet[e[0]] = 1; });
    offSet[toc] = 1;
    var offs = Object.keys(offSet).map(Number).sort(function (a, b) { return a - b; });
    // 1. copy everything (the TOC is rewritten at the end)
    var CH = 8 << 20;
    for (var o = 0; o < reader.size; o += CH) {
      var len = Math.min(CH, reader.size - o);
      await writer.write(o, await reader.read(o, len));
      if (progress) progress(o + len, reader.size);
    }
    // 2. replacements, exactly as ttdat.py
    var end = up(toc), appended = 0;
    for (var k = 0; k < list.length; k++) {
      var e = ent[list[k][0]], data = repl[list[k][1]];
      var oldOff = e[0], oldSize = e[2];
      var nxt = offs[offs.indexOf(oldOff) + 1];
      var cap = (oldOff % ALIGN === 0) ? Math.min(up(oldSize), nxt - oldOff) : oldSize;
      if (data.length <= cap && data.length > 0) {
        await writer.write(oldOff, data);
        if (data.length < oldSize) await writer.write(oldOff + data.length, new Uint8Array(oldSize - data.length));
        e[1] = e[2] = data.length;
      } else {
        if (!appended) await writer.write(toc, new Uint8Array(end - toc));
        await writer.write(end, data);
        e[0] = end; e[1] = e[2] = data.length;
        end = up(end + data.length);
        appended++;
      }
      e[3] = 0;
    }
    var newToc = toc;
    if (appended) ent.forEach(function (e) { newToc = Math.max(newToc, e[0] + e[1]); });
    for (var i = 0; i < ent.length; i++) for (var j = 0; j < 4; j++) put32(t, 8 + i * 16 + j * 4, ent[i][j]);
    await writer.write(newToc, t);
    await writer.truncate(newToc + t.length);
    var h = new Uint8Array(4); put32(h, 0, newToc);
    await writer.write(0, h);
    return newToc + t.length;
  }

  var L = g.LSW2 = g.LSW2 || {};
  L.ttdat = { parse: parse, readEntry: readEntry, replace: replace };
})(typeof window !== 'undefined' ? window : globalThis);
