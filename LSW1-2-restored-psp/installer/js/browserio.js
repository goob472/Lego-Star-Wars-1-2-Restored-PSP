/* Folder IO on top of the File System Access API (Chrome / Edge desktop). */
(function (g) {
  'use strict';
  var L = g.LSW2 = g.LSW2 || {};

  function fileIO(file) {
    return { size: file.size, name: file.name,
      read: async function (off, len) { return new Uint8Array(await file.slice(off, off + len).arrayBuffer()); } };
  }
  async function childCI(dir, name, kind) {
    for await (var entry of dir.values()) {
      if (entry.kind === kind && entry.name.toLowerCase() === name.toLowerCase()) return entry;
    }
    return null;
  }
  function srcDir(handle) {
    async function find(rel) {
      var parts = rel.split('/'), cur = handle;
      for (var i = 0; i < parts.length - 1; i++) { cur = await childCI(cur, parts[i], 'directory'); if (!cur) return null; }
      var fh = await childCI(cur, parts[parts.length - 1], 'file');
      return fh ? fileIO(await fh.getFile()) : null;
    }
    async function list() {
      var out = [];
      async function walk(dir, prefix) {
        for await (var e of dir.values()) {
          if (e.kind === 'directory') await walk(e, prefix + e.name + '/');
          else out.push(prefix + e.name);
        }
      }
      await walk(handle, '');
      return out;
    }
    return { handle: handle, name: handle.name, find: find, list: list };
  }
  function outDir(handle) {
    var d = srcDir(handle);
    d.create = async function (rel) {
      var parts = rel.split('/'), cur = handle;
      for (var i = 0; i < parts.length - 1; i++) cur = await cur.getDirectoryHandle(parts[i], { create: true });
      var fh = await cur.getFileHandle(parts[parts.length - 1], { create: true });
      var ws = await fh.createWritable({ keepExistingData: false });
      return {
        write: function (pos, u8) { return ws.write({ type: 'write', position: pos, data: u8 }); },
        truncate: function (n) { return ws.truncate(n); },
        close: function () { return ws.close(); }
      };
    };
    return d;
  }
  async function pick(id, mode) {
    return g.showDirectoryPicker({ id: id, mode: mode || 'read', startIn: 'documents' });
  }
  /* create OUT/name, or "name (2)" etc. if it already exists */
  async function freshSubdir(parent, name) {
    var n = name;
    for (var k = 2; k < 100; k++) {
      var exists = await childCI(parent, n, 'directory') || await childCI(parent, n, 'file');
      if (!exists) return parent.getDirectoryHandle(n, { create: true });
      n = name + ' (' + k + ')';
    }
    throw new Error('too many existing output folders');
  }
  L.browserIO = { srcDir: srcDir, outDir: outDir, pick: pick, freshSubdir: freshSubdir,
    supported: function () { return typeof g.showDirectoryPicker === 'function'; } };
})(typeof window !== 'undefined' ? window : globalThis);
