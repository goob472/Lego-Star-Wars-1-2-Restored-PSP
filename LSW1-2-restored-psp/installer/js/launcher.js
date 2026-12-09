/* Desktop launcher: a double-click .bat (cmd + PowerShell in one file) that opens the modded game full screen in
 * PPSSPP.  A web page cannot see full folder paths, so the installer leaves small marker files
 * (lsw2-game-<id>.id in the game folder, lsw2-ppsspp-<id>.id in the PPSSPP folder) and the launcher finds them on
 * its first run, then remembers the paths in %LOCALAPPDATA%\LSW1-2-Restored-PSP.  If PPSSPP was not set up in step 4 the
 * launcher asks once for PPSSPPWindows64.exe. */
(function (g) {
  'use strict';
  var L = g.LSW2 = g.LSW2 || {};

  function launchId() {
    var k = 'lsw2-launch-id', id = null;
    try { id = g.localStorage.getItem(k); } catch (e) {}
    if (!id || !/^[0-9a-f]{12}$/.test(id)) {
      var b = new Uint8Array(6); g.crypto.getRandomValues(b);
      id = Array.prototype.map.call(b, function (x) { return ('0' + x.toString(16)).slice(-2); }).join('');
      try { g.localStorage.setItem(k, id); } catch (e) {}
    }
    return id;
  }

  var PS = [
    "$ErrorActionPreference = 'SilentlyContinue'",
    "$id = '@ID@'",
    "$dir = Join-Path $env:LOCALAPPDATA 'LSW1-2-Restored-PSP'; $cfg = Join-Path $dir \"launcher-$id.txt\"",
    "$game = $null; $emu = $null",
    "if (Test-Path -LiteralPath $cfg) { $l = @(Get-Content -LiteralPath $cfg); $game = $l[0]; $emu = $l[1] }",
    "function Find-Marker($name) {",
    "  $roots = @($env:USERPROFILE) + @(Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Free -ne $null } | ForEach-Object { $_.Root })",
    "  foreach ($r in $roots) {",
    "    $f = Get-ChildItem -LiteralPath $r -Recurse -Force -File -Filter $name -ErrorAction SilentlyContinue | Select-Object -First 1",
    "    if ($f) { return $f.DirectoryName }",
    "  }",
    "}",
    "Add-Type -AssemblyName System.Windows.Forms",
    "if (-not $game -or -not (Test-Path -LiteralPath (Join-Path $game 'PSP_GAME\\SYSDIR\\EBOOT.BIN'))) {",
    "  Write-Host 'First launch: finding your modded LEGO Star Wars II folder (one time only, may take a minute)...'",
    "  $game = Find-Marker \"lsw2-game-$id.id\"",
    "}",
    "if (-not $game) { [System.Windows.Forms.MessageBox]::Show('Could not find the modded game folder. Run the installer again, then save a new launcher.', 'LEGO Star Wars II') | Out-Null; exit 1 }",
    "if (-not $emu -or -not (Test-Path -LiteralPath $emu)) {",
    "  $emu = $null",
    "  $d = Find-Marker \"lsw2-ppsspp-$id.id\"",
    "  foreach ($c in @($d, (Join-Path $env:ProgramFiles 'PPSSPP'), (Join-Path ${env:ProgramFiles(x86)} 'PPSSPP'))) {",
    "    if ($c -and -not $emu) { foreach ($x in 'PPSSPPWindows64.exe', 'PPSSPPWindows.exe') { $p = Join-Path $c $x; if (-not $emu -and (Test-Path -LiteralPath $p)) { $emu = $p } } }",
    "  }",
    "  if (-not $emu) {",
    "    $dlg = New-Object System.Windows.Forms.OpenFileDialog",
    "    $dlg.Title = 'Where is PPSSPP? Pick PPSSPPWindows64.exe'; $dlg.Filter = 'PPSSPP|PPSSPPWindows*.exe'",
    "    if ($dlg.ShowDialog() -eq 'OK') { $emu = $dlg.FileName } else { exit 1 }",
    "  }",
    "}",
    "New-Item -ItemType Directory -Force -Path $dir | Out-Null",
    "Set-Content -LiteralPath $cfg -Value @($game, $emu)",
    "Start-Process -FilePath $emu -ArgumentList @('--fullscreen', ('\"' + (Join-Path $game 'PSP_GAME\\SYSDIR\\EBOOT.BIN') + '\"'))"
  ];

  function batText(id) {
    var lines = [
      '<# : batch portion',
      '@echo off',
      'rem LEGO Star Wars II PSP mod launcher: double-click to play full screen in PPSSPP',
      'set "LSW2_SELF=%~f0"',
      'powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText($env:LSW2_SELF))"',
      'exit /b',
      '#>'
    ].concat(PS.map(function (s) { return s.replace('@ID@', id); }));
    return lines.join('\r\n') + '\r\n';
  }

  async function writeMarker(dirIO, kind, id) {
    var w = await dirIO.create('lsw2-' + kind + '-' + id + '.id');
    var b = new TextEncoder().encode('LSW2 mod launcher marker - lets the desktop launcher find this folder. Safe to delete if you remove the launcher.\r\n');
    await w.write(0, b); await w.truncate(b.length); await w.close();
  }

  /* Ask where to save (starts on the Desktop) and write the .bat.  Needs a click (user activation). */
  async function saveToDesktop(id) {
    var h = await g.showSaveFilePicker({ suggestedName: 'Play LEGO Star Wars II.bat', startIn: 'desktop',
      types: [{ description: 'Windows launcher', accept: { 'application/x-bat': ['.bat'] } }] });
    var ws = await h.createWritable();
    await ws.write(new TextEncoder().encode(batText(id)));
    await ws.close();
    return h.name;
  }

  L.launcher = { launchId: launchId, batText: batText, writeMarker: writeMarker, saveToDesktop: saveToDesktop };
})(typeof window !== 'undefined' ? window : globalThis);
