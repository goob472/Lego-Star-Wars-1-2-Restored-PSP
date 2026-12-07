/* Node implementations of the installer's folder IO (tests and command-line use). */
const fs = require('fs'), path = require('path');
function fileIO(full) {
  const size = fs.statSync(full).size;
  return { size, read: async (off, len) => { const b = Buffer.alloc(len); const fd = fs.openSync(full, 'r'); try { fs.readSync(fd, b, 0, len, off); } finally { fs.closeSync(fd); } return new Uint8Array(b.buffer, b.byteOffset, len); } };
}
function walk(root, rel = '') {
  let out = [];
  for (const e of fs.readdirSync(path.join(root, rel), { withFileTypes: true })) {
    const r = rel ? rel + '/' + e.name : e.name;
    if (e.isDirectory()) out = out.concat(walk(root, r)); else if (e.isFile()) out.push(r);
  }
  return out;
}
function findCI(root, rel) {
  let cur = root;
  for (const part of rel.split('/')) {
    if (!fs.existsSync(cur) || !fs.statSync(cur).isDirectory()) return null;
    const hit = fs.readdirSync(cur).find(n => n.toLowerCase() === part.toLowerCase());
    if (!hit) return null;
    cur = path.join(cur, hit);
  }
  return fs.statSync(cur).isFile() ? cur : null;
}
function srcDir(root) {
  return { find: async rel => { const f = findCI(root, rel); return f ? fileIO(f) : null; }, list: async () => walk(root) };
}
function outDir(root) {
  const d = srcDir(root);
  d.create = async rel => {
    const full = path.join(root, ...rel.split('/'));
    fs.mkdirSync(path.dirname(full), { recursive: true });
    const fd = fs.openSync(full, 'w+');
    return { write: async (pos, u8) => { fs.writeSync(fd, u8, 0, u8.length, pos); },
             truncate: async n => { fs.ftruncateSync(fd, n); }, close: async () => { fs.closeSync(fd); } };
  };
  return d;
}
function load() {
  for (const f of ['sha256', 'delta', 'ttdat', 'core']) require(path.join(__dirname, '..', 'installer', 'js', f + '.js'));
  return globalThis.LSW2;
}
module.exports = { srcDir, outDir, load };
