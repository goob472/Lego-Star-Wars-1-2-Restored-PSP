/* PPSSPP setup: find the memory stick folder of a PPSSPP install (portable or installed) and write the
 * recommended co-op network and 1080p full-screen settings into PSP/SYSTEM/ppsspp.ini.  A backup of the old
 * ini is written first (ppsspp.ini.lsw2-backup).  PPSSPP must be closed: it rewrites ppsspp.ini when it exits.
 *
 * Windows memstick rules (ppsspp.org "Save data and storage on Windows"): no installed.txt next to the exe ->
 * <exe folder>/memstick (portable); empty installed.txt -> Documents\PPSSPP; installed.txt holding a path -> that path. */
(function (g) {
  'use strict';
  var L = g.LSW2 = g.LSW2 || {};
  var INI = 'PSP/SYSTEM/ppsspp.ini';

  function dec(u8) { return new TextDecoder('utf-8', { ignoreBOM: true }).decode(u8); }  // keep a BOM if present
  function enc(s) { return new TextEncoder().encode(s); }

  /* dir: folder IO of the chosen PPSSPP folder.  Returns
   *  {kind:'portable', memstick:'memstick'}  memstick is a subfolder of the chosen folder
   *  {kind:'documents'} / {kind:'path', path}  the memstick lives elsewhere: the user must pick it
   *  {kind:'memstick'}  the chosen folder already is a memory stick folder (holds PSP/)
   *  {kind:'none'}      not a PPSSPP folder */
  async function locate(dir) {
    var exe = (await dir.find('PPSSPPWindows64.exe')) || (await dir.find('PPSSPPWindows.exe')) ||
              (await dir.find('PPSSPPWindowsARM64.exe'));
    if (!exe) {
      if ((await dir.find(INI)) || (await dir.find('PSP/SYSTEM/controls.ini'))) return { kind: 'memstick' };
      return { kind: 'none' };
    }
    var inst = await dir.find('installed.txt');
    if (!inst) return { kind: 'portable', memstick: 'memstick' };
    var p = dec(await inst.read(0, inst.size)).replace(/^﻿/, '').trim();
    return p ? { kind: 'path', path: p } : { kind: 'documents' };
  }

  /* settings: {section: {key: value}} -> new ini text (keeps every other line and comment) */
  function editIni(text, settings) {
    var nl = text.indexOf('\r\n') >= 0 || !text ? '\r\n' : '\n';
    var lines = text ? text.split(/\r?\n/) : [];
    if (lines.length && lines[lines.length - 1] === '') lines.pop();
    Object.keys(settings).forEach(function (sec) {
      var want = settings[sec], done = {}, start = -1, end = lines.length;
      for (var i = 0; i < lines.length; i++) {
        var m = /^\uFEFF?\s*\[(.+)\]\s*$/.exec(lines[i]);
        if (m) { if (start >= 0) { end = i; break; } if (m[1] === sec) start = i; }
      }
      if (start < 0) { lines.push('[' + sec + ']'); start = lines.length - 1; end = lines.length; }
      for (i = start + 1; i < end; i++) {
        var kv = /^\s*([^=;#\s][^=]*?)\s*=/.exec(lines[i]);
        if (kv && Object.prototype.hasOwnProperty.call(want, kv[1])) { lines[i] = kv[1] + ' = ' + want[kv[1]]; done[kv[1]] = 1; }
      }
      var add = Object.keys(want).filter(function (k) { return !done[k]; }).map(function (k) { return k + ' = ' + want[k]; });
      lines.splice.apply(lines, [end, 0].concat(add));
    });
    return lines.join(nl) + nl;
  }

  /* opts: {network: bool, server: 'socom.cc', display: bool} */
  function recommended(opts) {
    var s = {};
    if (opts.network) {
      s.Network = {
        EnableWlan: 'True',                 // ad-hoc networking on
        EnableAdhocServer: 'False',         // do not run the built-in server: both players use the same online server
        proAdhocServer: opts.server || 'socom.cc',
        AdhocServerRelayMode: '0',          // direct peer-to-peer (lowest latency), relay off
        EnableUPnP: 'True',                 // open the game ports on the router automatically
        UPnPUseOriginalPort: 'False',
        PortOffset: '10000'                 // PPSSPP default; both players must use the same value
      };
    }
    if (opts.display) {
      s.Graphics = {
        FullScreen: 'True',
        InternalResolution: '4',            // 4x PSP = 1920x1088, i.e. 1080p
        DisplayCropTo16x9: 'True'
      };
    }
    return s;
  }

  /* memstick: folder IO (with create) of the memory stick folder.  Returns {backup: bool, created: bool} */
  async function apply(memstick, opts) {
    var f = await memstick.find(INI), raw = f ? await f.read(0, f.size) : null, old = raw ? dec(raw) : '';
    if (raw) {   // byte-exact backup
      var w = await memstick.create(INI + '.lsw2-backup');
      await w.write(0, raw); await w.truncate(raw.length); await w.close();
    }
    var nu = enc(editIni(old, recommended(opts)));
    var w2 = await memstick.create(INI);
    await w2.write(0, nu); await w2.truncate(nu.length); await w2.close();
    return { backup: !!f, created: !f };
  }

  L.ppsspp = { locate: locate, editIni: editIni, recommended: recommended, apply: apply, INI: INI };
})(typeof window !== 'undefined' ? window : globalThis);
