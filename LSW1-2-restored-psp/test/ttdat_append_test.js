/* node test/ttdat_append_test.js ARCHIVE REPLDIR OUT - JS ttdat replace (to compare with tools/ttdat.py replace) */
const fs = require('fs'), path = require('path'), io = require('./nodeio');
const L = io.load();
const [arc, rdir, out] = process.argv.slice(2);
const repl = {};
(function walk(rel) { for (const e of fs.readdirSync(path.join(rdir, rel), { withFileTypes: true })) {
  const r = rel ? rel + '/' + e.name : e.name;
  if (e.isDirectory()) walk(r); else repl[r] = new Uint8Array(fs.readFileSync(path.join(rdir, r)));
} })('');
(async () => {
  const src = await io.srcDir(path.dirname(arc)).find(path.basename(arc));
  const w = await io.outDir(path.dirname(out)).create(path.basename(out));
  await L.ttdat.replace(src, w, repl); await w.close();
})();
