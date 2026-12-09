/* PS2 HD textures variant: release hashes only (no game data).  The textures themselves are converted at install
   time from the user's own PS2 disc by js/hdtex.js; these values let the installer prove its output is
   byte-identical to the tested HD build (work/hd_tex, built 2026-12-07, append mode, always-swizzled textures). */
(function (g) {
  (g.LSW2_DATA = g.LSW2_DATA || {}).hd = {
    id: 'hd',
    archive: 'PSP_GAME/USRDIR/pspdat.dat',
    archiveSize: 1286438472,
    archiveSha256: '4aa7c57bd91834f53b4c35384b7d420e05eeab7a31c7ea760ab024c620f48fa0',
    eboot: 'PSP_GAME/SYSDIR/EBOOT.BIN',
    ebootSha256: 'a18d9f37cb506b2dd436eb0afd3164190221e1a05c3630605e2f7f0f7ae6b90f'
  };
})(typeof window !== 'undefined' ? window : globalThis);
