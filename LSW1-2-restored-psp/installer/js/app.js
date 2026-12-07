/* Installer page logic. */
(function () {
  'use strict';
  var L = window.LSW2, IO = L.browserIO;
  var OUT_NAME = 'LSW2_BountyHunters_Restored';
  var picked = { psp: null, lsw2ps2: null, lsw1ps2: null };
  var okay = { psp: false, lsw2ps2: false, lsw1ps2: false };
  var busy = false;
  var $ = function (id) { return document.getElementById(id); };

  try { $('ver').textContent = ' Version ' + L.LSW2_DATA_MAIN().version + '.'; } catch (e) { $('ver').textContent = ' (installer data missing)'; }
  if (!IO.supported()) $('unsupported').hidden = false;

  function setStatus(kind, cls, msg) {
    var el = $('st-' + kind);
    el.className = 'status ' + (cls || '');
    el.textContent = msg;
  }
  function refresh() {
    $('install').disabled = busy || !okay.psp || !IO.supported();
    var hdData = window.LSW2_DATA && window.LSW2_DATA.hd, dinerData = window.LSW2_DATA && window.LSW2_DATA.diner;
    $('opt-hd').disabled = busy || !hdData || !okay.lsw2ps2;
    $('opt-diner').disabled = busy || !dinerData || !okay.lsw1ps2;
    if (hdData && !okay.lsw2ps2) $('opt-hd').checked = false;
    if (dinerData && !okay.lsw1ps2) $('opt-diner').checked = false;
    document.querySelectorAll('button[data-pick]').forEach(function (b) { b.disabled = busy || !IO.supported(); });
  }

  document.querySelectorAll('button[data-pick]').forEach(function (btn) {
    btn.addEventListener('click', async function () {
      var kind = btn.getAttribute('data-pick');
      var h;
      try { h = await IO.pick('lsw2-' + kind, 'read'); } catch (e) { return; } // cancelled
      picked[kind] = IO.srcDir(h);
      okay[kind] = false;
      refresh();
      setStatus(kind, '', 'Checking "' + h.name + '"...');
      try {
        var r = await L.identify(kind, picked[kind]);
        okay[kind] = r.ok;
        if (r.ok) setStatus(kind, 'ok', '"' + h.name + '": ' + L.DISCS[kind].label + ' found.');
        else setStatus(kind, 'bad', '"' + h.name + '": ' + r.problems.join(' '));
      } catch (e) {
        setStatus(kind, 'bad', 'Could not read the folder: ' + e.message);
      }
      refresh();
    });
  });

  function log(msg) { var el = $('log'); el.textContent += msg + '\n'; el.scrollTop = el.scrollHeight; }
  function fmt(n) { return (n / 1048576).toFixed(0) + ' MB'; }
  var lastLabel = '';
  function progress(label, done, total) {
    $('progress').hidden = false;
    var pct = total ? Math.min(100, done / total * 100) : 0;
    $('barFill').style.width = pct.toFixed(1) + '%';
    $('progressLabel').textContent = label + (total ? ' - ' + fmt(done) + ' of ' + fmt(total) : '');
    lastLabel = label;
  }

  $('install').addEventListener('click', async function () {
    var parent;
    try { parent = await IO.pick('lsw2-out', 'readwrite'); } catch (e) { return; }
    busy = true; refresh();
    $('log').textContent = ''; $('result').hidden = true;
    var started = Date.now();
    try {
      var outHandle = await IO.freshSubdir(parent, OUT_NAME);
      log('Output folder: ' + parent.name + '/' + outHandle.name);
      await L.install({ psp: picked.psp, out: IO.outDir(outHandle), log: log, progress: progress });
      progress('Done', 1, 1);
      var r = $('result');
      r.className = 'notice done';
      r.innerHTML = '<b>Installed.</b> Your modded game is in <code></code>. In PPSSPP use File &gt; Load and pick that folder ' +
        '(or <code>PSP_GAME/SYSDIR/EBOOT.BIN</code> in it). Took ' + Math.round((Date.now() - started) / 1000) + ' s.';
      r.querySelector('code').textContent = parent.name + '/' + outHandle.name;
      r.hidden = false;
    } catch (e) {
      log('ERROR: ' + e.message);
      var r2 = $('result');
      r2.className = 'notice';
      r2.textContent = 'Install stopped: ' + e.message + ' Nothing in your game folders was changed.';
      r2.hidden = false;
    }
    busy = false; refresh();
  });

  refresh();
})();
