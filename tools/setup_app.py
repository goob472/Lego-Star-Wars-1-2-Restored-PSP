r"""Setup.exe entry point (PyInstaller one-folder app) for the full build (tools/full_build.py).

    Setup.exe                     window (tools/setup_ui.py): drop in the three discs (folders or images), press Install
    Setup.exe --cli ARGS          full_build.py command line, no window (tests)
    Setup.exe [-I] SCRIPT.py ARGS run one of the bundled build scripts (full_build/pc_run_all start them this way
                                  through sys.executable); multiprocessing workers come back via freeze_support()
The build scripts are bundled as plain files under <bundle>/code (same layout as the project), so the tested scripts
run unchanged. No game data is included: everything is read from the player's own discs (folders or images).
"""
import multiprocessing
import os
import runpy
import subprocess
import sys

FROZEN = getattr(sys, 'frozen', False)
BUNDLE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CODE = os.path.join(BUNDLE, 'code') if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL_DIRS = ['tools', 'LSW1-PSP/tools', 'work/lsw1_levels/tools', 'work/diner/tools', 'LSW1-2-restored-psp/tools']
for _d in TOOL_DIRS:
    _p = os.path.join(CODE, *_d.split('/'))
    if _p not in sys.path: sys.path.append(_p)
if FROZEN:                                        # bundled third-party tools (FFmpeg: GPL, on the Mac LGPL; atracdenc: LGPL; see bin/)
    for exe, var in ((('vag2wav', 'FFMPEG'), ('atracdenc', 'ATRACDENC'), ('ffmpeg', 'FFMPEG_MOVIE')) if sys.platform == 'darwin' else      # tools/mac
                     (('ffmpeg.exe', 'FFMPEG'), ('atracdenc.exe', 'ATRACDENC'))):
        p = os.path.join(BUNDLE, 'bin', exe)
        if os.path.isfile(p): os.environ.setdefault(var, p)
    p = os.path.join(BUNDLE, 'bin', 'lswfast' + ('.dylib' if sys.platform == 'darwin' else '.dll'))      # our own: tools/fastlib
    if os.path.isfile(p): os.environ.setdefault('LSW_FASTLIB', p)


def run_script(argv):
    """`[-I] path.py args`: run that script as __main__ with its own folder first on sys.path (like python -I)."""
    if argv and argv[0] == '-I': argv = argv[1:]
    script = os.path.abspath(argv[0])
    sys.argv = [script] + argv[1:]
    sys.path.insert(0, os.path.dirname(script))
    os.environ['LSW_SETUP_MAIN'] = script          # for this script's multiprocessing workers (see mp_child_main)
    try:
        runpy.run_path(script, run_name='__main__')
    except SystemExit:
        raise
    except BaseException:
        import traceback
        traceback.print_exc(); sys.stderr.flush(); os._exit(1)
    try: sys.stdout.flush()
    except Exception: pass


def gui():
    import setup_ui                                # Qt; only the window needs it, not the build scripts this app starts
    sys.exit(setup_ui.run())


def no_console_windows():
    """Windowed app: start every child process (build scripts, FFmpeg, atracdenc) without a console window."""
    if os.name != 'nt' or not FROZEN: return
    init = subprocess.Popen.__init__

    def popen_init(self, *a, **k):
        fl = k.get('creationflags', 0)
        if len(a) < 14 and not fl & 0x18: k['creationflags'] = fl | 0x08000000
        init(self, *a, **k)
    subprocess.Popen.__init__ = popen_init


def mp_child_main():
    """A multiprocessing worker of a bundled script (cutaudio.py, install_lsw1_levels.py: Pool().imap(fn)): the pool
    pickles fn as `__main__.fn`, but in the frozen app a worker's __main__ is this file, so the workers could not
    find it and the pool sat idle for ever (the audio stage hung). Load the script's definitions into __main__
    before the worker starts (its `if __name__ == '__main__'` block does not run)."""
    script = os.environ.get('LSW_SETUP_MAIN')
    if not script or not any(a.startswith('--multiprocessing-fork') for a in sys.argv[1:]): return
    sys.path.insert(0, os.path.dirname(script))
    g = runpy.run_path(script, run_name='__mp_main__')
    m = sys.modules['__main__']
    for k, v in g.items():
        if not k.startswith('__') and not hasattr(m, k): setattr(m, k, v)


def main():
    no_console_windows()
    mp_child_main()
    multiprocessing.freeze_support()
    a = sys.argv[1:]
    if a and (a[0] == '-I' or a[0].lower().endswith('.py')):
        run_script(a)
    elif a and a[0] == '--cli':
        import full_build
        for s in (sys.stdout, sys.stderr):                     # a letter this console or file cannot hold is no reason to stop
            if hasattr(s, 'reconfigure'): s.reconfigure(errors='backslashreplace')
        sys.exit(full_build.main(a[1:]))
    else:
        gui()


if __name__ == '__main__':
    main()
