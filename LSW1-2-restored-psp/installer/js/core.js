/* Install pipeline, independent of the UI.  Works with any folder IO:
 *   source dir: find(rel) -> Promise<file|null> (case-insensitive), list() -> Promise<[rel...]>
 *   file:       {size, read(off, len) -> Promise<Uint8Array>}
 *   output dir: create(rel) -> Promise<writer {write(pos, u8), truncate(n), close()}>, find(rel) as above
 * Nothing is ever written to the source folders. */
(function (g) {
  'use strict';
  var L = g.LSW2 = g.LSW2 || {};
  var CHUNK = 8 << 20;

  var DISCS = {
    psp: { label: 'LEGO Star Wars II (PSP, US)', mark: 'UMD_DATA.BIN', id: 'ULUS-10155' },
    lsw2ps2: { label: 'LEGO Star Wars II (PS2, US)', mark: 'SLUS_214.09', dat: 'game.dat', datSize: 1739697816 },
    lsw1ps2: { label: 'LEGO Star Wars (PS2, US)', mark: 'SLUS_210.83', dat: 'GAME.DAT', datSize: 605460408 }
  };
  L.DISCS = DISCS;

  async function readAll(f) { return f.read(0, f.size); }
  async function hashFile(f, progress) {
    var h = new L.Sha256();
    for (var o = 0; o < f.size; o += CHUNK) {
      var n = Math.min(CHUNK, f.size - o);
      h.update(await f.read(o, n));
      if (progress) progress(o + n, f.size);
    }
    return h.hex();
  }
  L.hashFile = hashFile;

  function text(u8) { var s = ''; for (var i = 0; i < u8.length; i++) s += String.fromCharCode(u8[i]); return s; }

  /* Quick identification of a picked folder: {ok, problems: [...]} */
  async function identify(kind, dir) {
    var d = DISCS[kind], problems = [];
    if (kind === 'psp') {
      var data = L.LSW2_DATA_MAIN();
      var umd = await dir.find('UMD_DATA.BIN');
      if (!umd) return { ok: false, problems: ['UMD_DATA.BIN not found: pick the folder that holds UMD_DATA.BIN and PSP_GAME.'] };
      var id = text(await umd.read(0, Math.min(umd.size, 10)));
      if (id !== d.id) return { ok: false, problems: ['This is not the US PSP version (disc id ' + id + ', need ' + d.id + ').'] };
      for (var rel in data.files) {
        var want = data.files[rel], f = await dir.find(rel);
        if (!f) { problems.push(rel + ' is missing.'); continue; }
        if (f.size !== want.size) { problems.push(rel + ' has the wrong size (modified or a different release?).'); continue; }
        if (want.sha256 && f.size < (64 << 20) && (await hashFile(f)) !== want.sha256)
          problems.push(rel + ' is not the original US v1.01 file (already modded?).');
      }
      return { ok: !problems.length, problems: problems };
    }
    if (!(await dir.find(d.mark))) return { ok: false, problems: [d.mark + ' not found: this is not the US disc of ' + d.label + '.'] };
    var dat = await dir.find(d.dat);
    if (!dat) return { ok: false, problems: [d.dat + ' not found.'] };
    if (dat.size !== d.datSize) problems.push(d.dat + ' has an unexpected size (' + dat.size + ').');
    return { ok: !problems.length, problems: problems };
  }
  L.identify = identify;

  L.LSW2_DATA_MAIN = function () {
    if (!g.LSW2_DATA || !g.LSW2_DATA.main) throw new Error('installer data (data/main.js) not loaded');
    return g.LSW2_DATA.main;
  };

  async function copyFile(src, out, rel) {
    var w = await out.create(rel);
    for (var o = 0; o < src.size; o += CHUNK) await w.write(o, await src.read(o, Math.min(CHUNK, src.size - o)));
    await w.truncate(src.size);
    await w.close();
  }
  async function writeBytes(out, rel, u8) {
    var w = await out.create(rel);
    await w.write(0, u8);
    await w.truncate(u8.length);
    await w.close();
  }

  /* opts: {psp, out, log(msg), progress(stepLabel, done, total), verify (default true),
           hd: extracted LSW2 PS2 folder for the PS2 HD textures variant (or null)} */
  async function install(opts) {
    var data = L.LSW2_DATA_MAIN(), psp = opts.psp, out = opts.out;
    var log = opts.log || function () {}, prog = opts.progress || function () {};
    var verify = opts.verify !== false;

    log('Checking your LSW2 PSP folder...');
    var idr = await identify('psp', psp);
    if (!idr.ok) throw new Error(idr.problems.join(' '));

    // 1. new loose files (EBOOT.BIN, BOOT.BIN, PARAM.SFO), built in memory from the user's own files
    var built = {};
    for (var i = 0; i < data.outputs.length; i++) {
      var o = data.outputs[i];
      if (o.sameAs) { built[o.path] = built[o.sameAs]; continue; }
      var src = await readAll(await psp.find(o.from));
      var res = L.applyDelta(src, L.b64(o.delta));
      if (L.sha256(res) !== o.sha256) throw new Error('internal check failed for ' + o.path);
      built[o.path] = res;
    }

    // 2. archive entries
    var arcJobs = [];
    for (i = 0; i < data.archives.length; i++) {
      var a = data.archives[i], rd = await psp.find(a.path);
      if (!rd || rd.size !== a.size) throw new Error(a.path + ' is missing or not the original file.');
      var arc = await L.ttdat.parse(rd), repl = {};
      for (var k = 0; k < a.entries.length; k++) {
        var e = a.entries[k], orig = await L.ttdat.readEntry(rd, arc, e.name);
        if (L.sha256(orig) !== e.src.sha256) throw new Error(a.path + ': ' + e.name + ' is not the original file (already modded?).');
        var nb = L.applyDelta(orig, L.b64(e.delta));
        if (L.sha256(nb) !== e.sha256) throw new Error('internal check failed for ' + e.name);
        repl[e.name] = nb;
      }
      arcJobs.push({ a: a, rd: rd, repl: repl });
    }
    // 2b. optional PS2 HD textures, converted from the user's own PS2 disc (installer/js/hdtex.js)
    var hdData = null, want = {};
    data.outputs.forEach(function (x) { want[x.path] = x.sha256; });
    data.archives.forEach(function (x) { want[x.path] = x.outSha256; });
    if (opts.hd) {
      hdData = g.LSW2_DATA && g.LSW2_DATA.hd;
      if (!hdData || !L.hd) throw new Error('HD textures data is missing from this installer.');
      var gd = await opts.hd.find(DISCS.lsw2ps2.dat);
      if (!gd || gd.size !== DISCS.lsw2ps2.datSize) throw new Error('LEGO Star Wars II PS2: ' + DISCS.lsw2ps2.dat + ' is missing or not the original file.');
      log('Converting PS2 textures (this takes a few minutes)...');
      var job = arcJobs.filter(function (x) { return x.a.path === hdData.archive; })[0];
      var res = await L.hd.build({ rd: job.rd, arc: await L.ttdat.parse(job.rd) }, { rd: gd, arc: await L.ttdat.parse(gd) }, job.repl, prog);
      job.repl = res.repl;
      var hdBoot = L.hd.patchEboot(built[hdData.eboot], res.ratio);
      if (L.sha256(hdBoot) !== hdData.ebootSha256) throw new Error('internal check failed for the HD EBOOT');
      data.outputs.forEach(function (x) { if (x.path === hdData.eboot || x.sameAs === hdData.eboot) { built[x.path] = hdBoot; want[x.path] = hdData.ebootSha256; } });
      want[hdData.archive] = hdData.archiveSha256;
      log('Converted textures in ' + res.scenes + ' files.');
    }
    log('Your files are valid. Writing the modded game...');

    // 3. copy every other file unchanged
    var skip = {};
    data.outputs.forEach(function (x) { skip[x.path.toLowerCase()] = 1; });
    data.archives.forEach(function (x) { skip[x.path.toLowerCase()] = 1; });
    var files = (await psp.list()).filter(function (r) { return !skip[r.toLowerCase()]; });
    var total = 0, done = 0, sizes = {};
    for (i = 0; i < files.length; i++) { sizes[files[i]] = (await psp.find(files[i])).size; total += sizes[files[i]]; }
    for (i = 0; i < files.length; i++) {
      prog('Copying game files', done, total);
      await copyFile(await psp.find(files[i]), out, files[i]);
      done += sizes[files[i]];
    }
    prog('Copying game files', total, total);

    // 4. patched files
    for (var p in built) await writeBytes(out, p, built[p]);
    log('Wrote EBOOT.BIN, BOOT.BIN and PARAM.SFO.');

    // 5. archives
    for (i = 0; i < arcJobs.length; i++) {
      var j = arcJobs[i], w = await out.create(j.a.path);
      var size = await L.ttdat.replace(j.rd, w, j.repl, function (d, t) { prog('Writing ' + j.a.path.split('/').pop(), d, t); });
      await w.close();
      log('Wrote ' + j.a.path + ' (' + size + ' bytes).');
    }

    // 6. read everything back and compare with the release hashes
    if (verify) {
      log('Verifying the result...');
      for (i = 0; i < data.outputs.length; i++) {
        var f = await out.find(data.outputs[i].path);
        if (!f || (await hashFile(f)) !== want[data.outputs[i].path]) throw new Error('Verification failed: ' + data.outputs[i].path);
      }
      for (i = 0; i < data.archives.length; i++) {
        var af = await out.find(data.archives[i].path);
        var hh = await hashFile(af, function (d, t) { prog('Verifying pspdat.dat', d, t); });
        if (hh !== want[data.archives[i].path]) throw new Error('Verification failed: ' + data.archives[i].path);
      }
      log('Verified: every modded file matches the release build exactly.');
    }
    return { ok: true };
  }
  L.install = install;
})(typeof window !== 'undefined' ? window : globalThis);
