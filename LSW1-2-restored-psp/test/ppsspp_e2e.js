/* Browser test of step 4 (PPSSPP setup) with mocked folder pickers (OPFS): portable and installed layouts.
 *   node test/ppsspp_e2e.js  (needs Playwright; set PLAYWRIGHT to its path if not global) */
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const inst = path.join(__dirname, '..', 'installer');
const SAMPLE = '﻿[General]\r\nFirstRun = False\r\n[Graphics]\r\nFullScreen = False\r\nInternalResolution = 1\r\n[Network]\r\nEnableWlan = False\r\nproAdhocServer = myserver.example\r\n';
const server = http.createServer((req, res) => {
  const f = path.join(inst, req.url === '/' ? 'web-installer.html' : decodeURIComponent(req.url.split('?')[0]));
  if (!fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200); fs.createReadStream(f).pipe(res);
}).listen(0, '127.0.0.1', async () => {
  const browser = await chromium.launch(), page = await browser.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  await page.addInitScript(() => {
    window.__pick = {};
    window.showDirectoryPicker = async o => (await navigator.storage.getDirectory()).getDirectoryHandle(window.__pick[o.id], { create: true });
  });
  await page.goto('http://127.0.0.1:' + server.address().port + '/');
  await page.evaluate(() => { document.getElementById('step4').hidden = false; });   // normally shown once all game folders check out
  const read = p => page.evaluate(async p => { let d = await navigator.storage.getDirectory(); const parts = p.split('/');
    for (const x of parts.slice(0, -1)) d = await d.getDirectoryHandle(x); return new TextDecoder('utf-8', { ignoreBOM: true }).decode(await (await (await d.getFileHandle(parts.at(-1))).getFile()).arrayBuffer()); }, p);
  await page.evaluate(async (ini) => {
    const root = await navigator.storage.getDirectory();
    async function put(p, txt) { let d = root; const parts = p.split('/'); for (const x of parts.slice(0, -1)) d = await d.getDirectoryHandle(x, { create: true });
      const w = await (await d.getFileHandle(parts.at(-1), { create: true })).createWritable(); await w.write(txt); await w.close(); }
    await put('portable/PPSSPPWindows64.exe', 'x'); await put('portable/memstick/PSP/SYSTEM/ppsspp.ini', ini);
    await put('installed/PPSSPPWindows64.exe', 'x'); await put('installed/installed.txt', '');
    await put('docs_ppsspp/PSP/SYSTEM/controls.ini', 'x');
  }, SAMPLE);
  let bad = 0;
  // portable
  await page.evaluate(() => { __pick['lsw2-ppsspp'] = 'portable'; });
  await page.click('#pp-pick'); await page.waitForFunction(() => /portable PPSSPP/.test(document.getElementById('pp-status').textContent));
  console.log('portable:', await page.textContent('#pp-status'));
  await page.click('#pp-apply'); await page.waitForFunction(() => /btn-success/.test(document.getElementById('pp-apply').className) || /Could not/.test(document.getElementById('pp-status').textContent));
  console.log(' ->', await page.textContent('#pp-status'));
  if (process.env.SHOT) await page.waitForTimeout(400), await (await page.$("#step4")).screenshot({ path: process.env.SHOT });
  if (!(await page.getAttribute('#pp-apply', 'class')).includes('btn-success')) { bad++; console.log('apply button not green'); }
  await page.fill('#pp-server', 'socom.cc ');
  if (!(await page.getAttribute('#pp-apply', 'class')).includes('btn-primary')) { bad++; console.log('apply button did not reset'); }
  await page.fill('#pp-server', 'socom.cc');
  const ini = await read('portable/memstick/PSP/SYSTEM/ppsspp.ini'), bak = await read('portable/memstick/PSP/SYSTEM/ppsspp.ini.lsw2-backup');
  for (const want of ['FullScreen = True', 'InternalResolution = 4', 'EnableWlan = True', 'proAdhocServer = socom.cc', 'AdhocServerRelayMode = 0', 'EnableUPnP = True', 'FirstRun = False'])
    if (!ini.includes(want)) { bad++; console.log('missing', want); }
  if (bak !== SAMPLE) { bad++; console.log('backup differs'); }
  // installed (empty installed.txt -> Documents\PPSSPP)
  await page.evaluate(() => { __pick['lsw2-ppsspp'] = 'installed'; __pick['lsw2-ppsspp-ms'] = 'docs_ppsspp'; });
  await page.click('#pp-pick'); await page.waitForFunction(() => !document.getElementById('pp-pick-ms').hidden);
  console.log('installed:', await page.textContent('#pp-status'));
  await page.click('#pp-pick-ms'); await page.waitForFunction(() => /settings go in/.test(document.getElementById('pp-status').textContent));
  await page.click('#pp-apply'); await page.waitForFunction(() => /btn-success/.test(document.getElementById('pp-apply').className) || /Could not/.test(document.getElementById('pp-status').textContent));
  console.log(' ->', await page.textContent('#pp-status'));
  const ini2 = await read('docs_ppsspp/PSP/SYSTEM/ppsspp.ini');
  if (!ini2.includes('InternalResolution = 4') || !ini2.includes('EnableUPnP = True')) { bad++; console.log('new ini wrong:\n' + ini2); }
  if (errors.length) { bad++; console.log(errors); }
  console.log(bad ? 'PPSSPP E2E FAILED' : 'PPSSPP E2E OK');
  await browser.close(); server.close(); process.exit(bad ? 1 : 0);
});
