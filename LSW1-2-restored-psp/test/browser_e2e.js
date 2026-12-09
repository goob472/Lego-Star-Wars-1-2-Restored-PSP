/* Browser end-to-end test of installer/web-installer.html with a mocked folder picker backed by OPFS.
 *   node test/browser_e2e.js FAKE_DATA.js FAKE_PSP_DIR EXPECTED_GAME_DIR
 * Serves the installer over http://127.0.0.1, copies FAKE_PSP_DIR into the browser's private file system, clicks
 * through the page and compares every output file with EXPECTED_GAME_DIR (made by build.py --game).
 * HD option: set HD_PS2_DIR (fake LSW2 PS2 folder, test/make_fake_hd.py) and HD_REF (JSON {ebootSha256,
 * archiveSha256} of the Python reference build); EXPECTED_GAME_DIR must then hold the HD reference files. */
const http = require('http'), fs = require('fs'), path = require('path'), crypto = require('crypto');
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const [dataJs, fakeDir, expDir] = process.argv.slice(2).map(p => path.resolve(p));
const inst = path.join(__dirname, '..', 'installer');
function walk(root, rel = '') { let o = []; for (const e of fs.readdirSync(path.join(root, rel), { withFileTypes: true })) { const r = rel ? rel + '/' + e.name : e.name; if (e.isDirectory()) o = o.concat(walk(root, r)); else o.push(r); } return o; }
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  let f;
  if (u === '/data/main.js') f = dataJs;
  else if (u.startsWith('/fake/')) f = path.join(fakeDir, u.slice(6));
  else if (u.startsWith('/ps2/')) f = path.join(process.env.HD_PS2_DIR, u.slice(5));
  else f = path.join(inst, u === '/' ? 'web-installer.html' : u);
  if (!fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200); fs.createReadStream(f).pipe(res);
}).listen(0, '127.0.0.1', async () => {
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript(() => {
    window.showDirectoryPicker = async (o) => {
      const root = await navigator.storage.getDirectory();
      return root.getDirectoryHandle({ 'lsw2-out': 'out', 'lsw2-lsw2ps2': 'ps2a', 'lsw2-lsw1ps2': 'ps2b' }[o.id] || 'psp', { create: true });
    };
    window.showSaveFilePicker = async (o) => (await navigator.storage.getDirectory()).getFileHandle(o.suggestedName, { create: true });
  });
  await page.goto(base + '/');
  const files = walk(fakeDir);
  await page.evaluate(async (files) => {
    const root = await navigator.storage.getDirectory();
    for (const n of ['psp', 'out']) await root.removeEntry(n, { recursive: true }).catch(() => {});
    const psp = await root.getDirectoryHandle('psp', { create: true });
    for (const rel of files) {
      const parts = rel.split('/'); let d = psp;
      for (const p of parts.slice(0, -1)) d = await d.getDirectoryHandle(p, { create: true });
      const w = await (await d.getFileHandle(parts.at(-1), { create: true })).createWritable();
      await w.write(await (await fetch('/fake/' + rel)).arrayBuffer()); await w.close();
    }
  }, files);
  await page.click('button[data-pick="psp"]');
  await page.waitForFunction(() => /is valid|:/.test(document.getElementById('st-psp').textContent) && !/Checking/.test(document.getElementById('st-psp').textContent));
  console.log('PSP status:', await page.textContent('#st-psp'));
  // the PS2 folders are only identified (marker file + dat size); use tiny stand-ins with the sizes patched to match
  await page.evaluate(async () => {
    const root = await navigator.storage.getDirectory();
    async function put(dir, name, txt) { const d = await root.getDirectoryHandle(dir, { create: true });
      const w = await (await d.getFileHandle(name, { create: true })).createWritable(); await w.write(txt); await w.close(); }
    await put('ps2b', 'SLUS_210.83', 'x'); await put('ps2b', 'GAME.DAT', 'abcdef');
    LSW2.DISCS.lsw1ps2.datSize = 6;
  });
  const hdDir = process.env.HD_PS2_DIR;
  await page.evaluate(async (hd) => {
    const root = await navigator.storage.getDirectory();
    const d = await root.getDirectoryHandle('ps2a', { create: true });
    async function put(name, body) { const w = await (await d.getFileHandle(name, { create: true })).createWritable(); await w.write(body); await w.close(); }
    await put('SLUS_214.09', 'x');
    if (hd) { const b = await (await fetch('/ps2/game.dat')).arrayBuffer(); await put('game.dat', b); LSW2.DISCS.lsw2ps2.datSize = b.byteLength; Object.assign(LSW2_DATA.hd, hd); }
    else { await put('game.dat', 'abcd'); LSW2.DISCS.lsw2ps2.datSize = 4; }
  }, hdDir ? JSON.parse(fs.readFileSync(process.env.HD_REF, 'utf8')) : null);
  if (!(await page.isVisible('#row-lsw1ps2')) || !(await page.isHidden('#step3'))) { console.log('steps shown too early'); process.exitCode = 1; }
  for (const k of ['lsw2ps2', 'lsw1ps2']) {
    await page.click('button[data-pick="' + k + '"]');
    await page.waitForFunction(k => /is valid/.test(document.getElementById('st-' + k).textContent), k);
  }
  await page.waitForSelector('#step3', { state: 'visible' });
  await page.click('#install');   // no output folder yet: must refuse
  if (!/Required/.test(await page.textContent('#st-out'))) { console.log('missing output folder not flagged'); process.exitCode = 1; }
  await page.click('#out-pick');
  if (hdDir) await page.check('#opt-hd');
  await page.click('#install');
  await page.waitForFunction(() => !document.getElementById('result').hidden, null, { timeout: 600000 });
  console.log('Result:', (await page.textContent('#result')).trim());
  await page.click('#result button');
  await page.waitForFunction(() => /Saved|Could not/.test(document.getElementById('result').textContent));
  const bat = await page.evaluate(async () => (await (await (await navigator.storage.getDirectory()).getFileHandle('Play LEGO Star Wars II.bat')).getFile()).text());
  const id = await page.evaluate(() => localStorage.getItem('lsw2-launch-id'));
  const batOk = bat.startsWith('<# :') && bat.includes("$id = '" + id + "'") && bat.includes('--fullscreen') && bat.includes('\r\n');
  console.log('Launcher saved:', batOk ? 'ok (' + bat.length + ' bytes, id ' + id + ')' : 'BAD');
  console.log('Log:\n' + (await page.textContent('#log')).trim());
  const got = await page.evaluate(async () => {
    const root = await navigator.storage.getDirectory();
    const out = await (await root.getDirectoryHandle('out')).getDirectoryHandle('LSW1-2 Restored PSP');
    const res = {};
    async function w(d, pre) { for await (const e of d.values()) { if (e.kind === 'directory') await w(e, pre + e.name + '/'); else res[pre + e.name] = LSW2.sha256(new Uint8Array(await (await e.getFile()).arrayBuffer())); } }
    await w(out, ''); return res;
  });
  const exp = {};
  for (const r of walk(expDir)) exp[r] = crypto.createHash('sha256').update(fs.readFileSync(path.join(expDir, r))).digest('hex');
  let bad = batOk ? 0 : 1;
  const marker = 'lsw2-game-' + id + '.id';
  if (!got[marker]) { bad++; console.log('game marker missing'); }
  delete got[marker];
  for (const k of new Set([...Object.keys(exp), ...Object.keys(got)])) if (exp[k] !== got[k]) { bad++; console.log('MISMATCH', k); }
  if (errors.length) { bad++; console.log('page errors:', errors); }
  console.log(bad ? 'BROWSER E2E FAILED' : 'BROWSER E2E OK: ' + Object.keys(exp).length + ' files identical');
  await browser.close(); server.close(); process.exit(bad ? 1 : 0);
});
