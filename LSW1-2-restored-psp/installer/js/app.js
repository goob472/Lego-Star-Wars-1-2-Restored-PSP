/* Installer page logic (Bootstrap 5 markup in web-installer.html).  Every action validates its inputs first and
 * shows what is missing or wrong in small red text next to the input. */
(function () {
  'use strict';
  var L = window.LSW2, IO = L.browserIO;
  var OUT_NAME = 'LSW1-2 Restored PSP';
  var picked = { psp: null, lsw2ps2: null, lsw1ps2: null };
  var okay = { psp: false, lsw2ps2: false, lsw1ps2: false };
  var busy = false;
  var $ = function (id) { return document.getElementById(id); };
  var ICON = { ok: 'bi-check-circle-fill', bad: 'bi-x-circle-fill', warn: 'bi-exclamation-triangle-fill', busy: 'bi-hourglass-split', none: '' };
  var CLS = { ok: 'text-success', bad: 'text-danger', warn: 'text-warning-emphasis', busy: 'text-body-secondary', none: 'text-body-secondary' };

  /* status line: kind ok | bad | warn | busy | none */
  function show(el, kind, msg) {
    el.className = 'small mt-2 ' + CLS[kind];
    el.textContent = '';
    if (ICON[kind]) { var i = document.createElement('i'); i.className = 'bi ' + ICON[kind] + ' me-1'; el.appendChild(i); }
    el.appendChild(document.createTextNode(msg));
  }
  function err(id, msg) {   // small red validation text; msg '' hides it
    var el = $(id);
    el.textContent = '';
    if (msg) { var i = document.createElement('i'); i.className = 'bi bi-exclamation-circle me-1'; el.appendChild(i); el.appendChild(document.createTextNode(msg)); }
    el.hidden = !msg;
  }
  L.ui = { show: show, err: err };

  try { $('ver').textContent = ' Version ' + L.LSW2_DATA_MAIN().version + '.'; } catch (e) { $('ver').textContent = ' (installer data missing)'; }
  if (!IO.supported()) $('unsupported').hidden = false;

  function refresh() {
    var dis = busy || !IO.supported();
    $('install').disabled = dis;
    var hdData = window.LSW2_DATA && window.LSW2_DATA.hd, dinerData = window.LSW2_DATA && window.LSW2_DATA.diner;
    $('opt-hd').disabled = dis || !hdData;
    $('opt-diner').disabled = dis || !dinerData;
    document.querySelectorAll('button[data-pick]').forEach(function (b) { b.disabled = dis; });
    // reveal folders and steps in order: PSP -> LSW2 PS2 -> LSW1 PS2 -> steps 2-4
    $('row-lsw2ps2').hidden = !(okay.psp || picked.lsw2ps2);
    $('row-lsw1ps2').hidden = !((okay.psp && okay.lsw2ps2) || picked.lsw1ps2);
    var rows = document.querySelectorAll('.folder-row'), last = null;
    rows.forEach(function (r) { r.classList.remove('last-shown'); if (!r.hidden) last = r; });
    if (last) last.classList.add('last-shown');
    var all = okay.psp && okay.lsw2ps2 && okay.lsw1ps2;
    ['step2', 'step3', 'step4'].forEach(function (id) { $(id).hidden = !all; });
  }

  /* returns true if the install can start; marks every problem in red */
  function validateInstall() {
    var ok = true;
    var need = { psp: 'Required: choose your extracted LEGO Star Wars II PSP folder.',
                 lsw2ps2: 'Required: choose your extracted LEGO Star Wars II PS2 folder.',
                 lsw1ps2: 'Required: choose your extracted LEGO Star Wars PS2 folder.' };
    for (var k in need) {
      if (!picked[k]) { show($('st-' + k), 'bad', need[k]); ok = false; }
      else if (!okay[k]) ok = false;   // its own red message is already shown
    }
    if ($('opt-hd').checked && !okay.lsw2ps2) {
      err('err-hd', 'The HD textures option needs your LEGO Star Wars II PS2 folder (step 1).');
      if (!picked.lsw2ps2) show($('st-lsw2ps2'), 'bad', 'Required for the HD textures option.');
      ok = false;
    } else err('err-hd', '');
    if ($('opt-diner').checked && !okay.lsw1ps2) {
      err('err-diner', "The Dexter's Diner option needs your LEGO Star Wars PS2 folder (step 1).");
      if (!picked.lsw1ps2) show($('st-lsw1ps2'), 'bad', "Required for the Dexter's Diner option.");
      ok = false;
    } else err('err-diner', '');
    err('err-install', ok ? '' : 'Fix the items marked in red above, then try again.');
    return ok;
  }
  ['opt-hd', 'opt-diner'].forEach(function (id) { $(id).addEventListener('change', function () { err('err-' + id.slice(4), ''); }); });

  document.querySelectorAll('button[data-pick]').forEach(function (btn) {
    btn.addEventListener('click', async function () {
      var kind = btn.getAttribute('data-pick');
      var h;
      try { h = await IO.pick('lsw2-' + kind, 'read'); } catch (e) { return; } // cancelled
      picked[kind] = IO.srcDir(h);
      okay[kind] = false;
      refresh();
      show($('st-' + kind), 'busy', 'Checking "' + h.name + '"...');
      try {
        var r = await L.identify(kind, picked[kind]);
        okay[kind] = r.ok;
        if (r.ok) show($('st-' + kind), 'ok', '"' + h.name + '": ' + L.DISCS[kind].label + ' found.');
        else show($('st-' + kind), 'bad', '"' + h.name + '": ' + r.problems.join(' '));
      } catch (e) {
        show($('st-' + kind), 'bad', 'Could not read the folder: ' + e.message);
      }
      if (okay[kind]) err('err-install', '');
      refresh();
    });
  });

  function log(msg) { var el = $('log'); el.textContent += msg + '\n'; el.scrollTop = el.scrollHeight; }
  function fmt(n) { return (n / 1048576).toFixed(0) + ' MB'; }
  function progress(label, done, total) {
    $('progress').hidden = false;
    var pct = total ? Math.min(100, done / total * 100) : 0;
    $('barFill').style.width = pct.toFixed(1) + '%';
    $('progressLabel').textContent = label + (total ? ' - ' + fmt(done) + ' of ' + fmt(total) : '');
  }

  $('install').addEventListener('click', async function () {
    if (!validateInstall()) return;
    var parent;
    try { parent = await IO.pick('lsw2-out', 'readwrite'); } catch (e) { return; }
    busy = true; refresh();
    $('log').textContent = ''; $('result').hidden = true;
    var started = Date.now();
    var r = $('result');
    try {
      var outHandle = await IO.freshSubdir(parent, OUT_NAME);
      log('Output folder: ' + parent.name + '/' + outHandle.name);
      await L.install({ psp: picked.psp, out: IO.outDir(outHandle), log: log, progress: progress });
      var wantLauncher = $('opt-launcher').checked && L.launcher;
      if (wantLauncher) await L.launcher.writeMarker(IO.outDir(outHandle), 'game', L.launcher.launchId());
      progress('Done', 1, 1);
      r.className = 'alert alert-success mt-3 mb-0';
      r.innerHTML = '<i class="bi bi-check-circle-fill me-1"></i><b>Installed.</b> Your modded game is in <code></code>. In PPSSPP use File &gt; Load and pick that folder ' +
        '(or <code>PSP_GAME/SYSDIR/EBOOT.BIN</code> in it). Took ' + Math.round((Date.now() - started) / 1000) + ' s.';
      r.querySelector('code').textContent = parent.name + '/' + outHandle.name;
      if (wantLauncher) {
        var p = document.createElement('div'), b = document.createElement('button'), st = document.createElement('div');
        p.className = 'mt-2';
        b.className = 'btn btn-success btn-sm'; b.innerHTML = '<i class="bi bi-display me-1"></i>Save launcher to Desktop';
        st.className = 'small mt-1';
        b.addEventListener('click', async function () {
          try { var n = await L.launcher.saveToDesktop(L.launcher.launchId()); show(st, 'ok', 'Saved "' + n + '". Double-click it to play.'); }
          catch (e) { if (e.name !== 'AbortError') show(st, 'bad', 'Could not save the launcher: ' + e.message); }
        });
        p.appendChild(b); p.appendChild(st); r.appendChild(p);
      }
      r.hidden = false;
    } catch (e) {
      log('ERROR: ' + e.message);
      r.className = 'alert alert-danger mt-3 mb-0';
      r.textContent = 'Install stopped: ' + e.message + ' Nothing in your game folders was changed.';
      r.hidden = false;
    }
    busy = false; refresh();
  });

  refresh();
})();

/* Step 4: PPSSPP setup */
(function () {
  'use strict';
  var L = window.LSW2, IO = L.browserIO, P = L.ppsspp, U = L.ui;
  var $ = function (id) { return document.getElementById(id); };
  var memstick = null, needMs = false;
  var st = function (k, m) { U.show($('pp-status'), k, m); };
  if (!IO.supported()) ['pp-pick', 'pp-pick-ms', 'pp-apply'].forEach(function (id) { $(id).disabled = true; });

  function serverError(v) {
    if (!v) return 'Enter an ad hoc server address (for example socom.cc). Both players must use the same one.';
    if (/\s/.test(v) || /^[a-z]+:\/\//i.test(v) || /[\/:]/.test(v)) return 'Enter only the server name or IP address, without http://, port or slashes.';
    if (!/^(localhost|(\d{1,3}\.){3}\d{1,3}|([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})$/i.test(v)) return 'This does not look like a server name or IP address.';
    return '';
  }
  function checkServer() {
    var e = $('pp-net').checked ? serverError($('pp-server').value.trim()) : '';
    $('pp-server').classList.toggle('is-invalid', !!e);
    $('err-server').textContent = e;
    return !e;
  }
  $('pp-server').addEventListener('input', checkServer);
  ['pp-net', 'pp-disp'].forEach(function (id) { $(id).addEventListener('change', function () { U.err('err-ppopts', ''); checkServer(); }); });

  $('pp-pick').addEventListener('click', async function () {
    var h;
    try { h = await IO.pick('lsw2-ppsspp', 'readwrite'); } catch (e) { return; }
    memstick = null; needMs = false; $('pp-pick-ms').hidden = true;
    var dir = IO.outDir(h), r = await P.locate(dir);
    if (r.kind !== 'none' && r.kind !== 'memstick' && L.launcher) {   // lets the desktop launcher find this PPSSPP
      try { await L.launcher.writeMarker(dir, 'ppsspp', L.launcher.launchId()); } catch (e) {}
    }
    if (r.kind === 'portable') {
      memstick = IO.outDir(await h.getDirectoryHandle(r.memstick, { create: true }));
      st('ok', '"' + h.name + '": portable PPSSPP, settings go in ' + h.name + '\\memstick\\PSP\\SYSTEM\\ppsspp.ini.');
    } else if (r.kind === 'memstick') {
      memstick = dir;
      st('ok', '"' + h.name + '": PPSSPP memory stick folder.');
    } else if (r.kind === 'documents' || r.kind === 'path') {
      var where = r.kind === 'documents' ? 'Documents\\PPSSPP' : r.path;
      needMs = true;
      st('warn', 'This PPSSPP is installed and keeps its settings in ' + where + '. Click "Choose memory stick folder" and pick that folder.');
      $('pp-pick-ms').hidden = false;
    } else {
      st('bad', '"' + h.name + '" has no PPSSPPWindows64.exe. Pick the folder PPSSPP is installed in.');
    }
  });

  $('pp-pick-ms').addEventListener('click', async function () {
    var h;
    try { h = await IO.pick('lsw2-ppsspp-ms', 'readwrite'); } catch (e) { return; }
    var d = IO.outDir(h);
    if (!(await d.find('PSP/SYSTEM/ppsspp.ini')) && !(await d.find('PSP/SYSTEM/controls.ini'))) {
      memstick = null;
      st('bad', '"' + h.name + '" is not a PPSSPP memory stick folder (no PSP\\SYSTEM settings inside). Run PPSSPP once, close it, and pick the folder named above.');
      return;
    }
    memstick = d; needMs = false;
    st('ok', '"' + h.name + '": settings go in ' + h.name + '\\PSP\\SYSTEM\\ppsspp.ini.');
  });

  $('pp-apply').addEventListener('click', async function () {
    var ok = true;
    if (!$('pp-net').checked && !$('pp-disp').checked) { U.err('err-ppopts', 'Tick at least one of the two settings groups.'); ok = false; } else U.err('err-ppopts', '');
    if (!checkServer()) ok = false;
    if (!memstick) {
      if (needMs) st('bad', 'Required: choose the memory stick folder named above.');
      else st('bad', 'Required: choose your PPSSPP folder first.');
      ok = false;
    }
    if (!ok) return;
    $('pp-apply').disabled = true;
    try {
      var r = await P.apply(memstick, { network: $('pp-net').checked, display: $('pp-disp').checked, server: $('pp-server').value.trim() });
      st('ok', 'PPSSPP settings applied' + (r.backup ? ' (old settings saved as ppsspp.ini.lsw2-backup).' : ' (new settings file created).') +
        ' Start PPSSPP and load the modded game. For co-op, both players need these settings.');
    } catch (e) { st('bad', 'Could not write the settings: ' + e.message); }
    $('pp-apply').disabled = false;
  });
})();
