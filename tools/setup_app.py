r"""Setup.exe entry point (PyInstaller one-folder app) for the full build (tools/full_build.py).

    Setup.exe                     window: pick the three discs (folders or images) and an output folder, press Install
    Setup.exe --cli ARGS          full_build.py command line, no window (tests)
    Setup.exe [-I] SCRIPT.py ARGS run one of the bundled build scripts (full_build/pc_run_all start them this way
                                  through sys.executable); multiprocessing workers come back via freeze_support()
The build scripts are bundled as plain files under <bundle>/code (same layout as the project), so the tested scripts
run unchanged. No game data is included: everything is read from the player's own discs (folders or images).
"""
import multiprocessing
import os
import queue
import runpy
import subprocess
import sys
import threading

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


DISC_SLOTS = [('lsw2_psp', 'LEGO Star Wars II - PSP (ULUS-10155)', 'PSP_GAME/USRDIR/pspdat.dat'),
              ('lsw2_ps2', 'LEGO Star Wars II - PS2 (SLUS-21409)', 'SLUS_214.09'),
              ('lsw1_ps2', 'LEGO Star Wars - PS2 (SLUS-21083)', 'SLUS_210.83')]


def gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import full_build as FB

    root = tk.Tk(); root.title('LEGO Star Wars 1&2 Restored PSP - Setup'); root.minsize(720, 520)
    frm = ttk.Frame(root, padding=12); frm.pack(fill='both', expand=True); frm.columnconfigure(1, weight=1)
    ttk.Label(frm, text='Builds the modded game from your own discs: a disc image (.iso, .cso, .chd, .cue/.bin) or an '
                        'extracted folder. No game data is included or downloaded.',
              wraplength=680).grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 10))
    var = {k: tk.StringVar() for k, _, _ in DISC_SLOTS}
    mac = sys.platform == 'darwin'               # inside a .app nothing may be written: the home folder instead of "next to Setup"
    out = tk.StringVar(value=os.path.join(os.path.expanduser('~') if mac else os.path.dirname(os.path.abspath(sys.executable)), 'LSW1-2 Restored PSP'))

    def browse(k, title, probe, image):
        if image:                                    # #19: the image is read by the build (tools/discimg.py), not extracted here
            import discimg
            p = filedialog.askopenfilename(title=title, filetypes=[('Disc images', ' '.join('*' + e for e in discimg.EXTS)),
                                                                     ('All files', '*')])
            if not p: return
            why = discimg.probe(p, probe)
            if why: messagebox.showerror('Setup', '%s cannot be used as %s:\n%s' % (p, title, why)); return
        else:
            p = filedialog.askdirectory(title=title)
            if not p: return
            if not FB.find(p, probe):
                messagebox.showerror('Setup', '%s does not look like %s (no %s).' % (p, title, probe)); return
        var[k].set(os.path.normpath(p))

    for i, (k, title, probe) in enumerate(DISC_SLOTS):
        ttk.Label(frm, text=title).grid(row=1 + i, column=0, sticky='w', pady=2)
        ttk.Entry(frm, textvariable=var[k]).grid(row=1 + i, column=1, sticky='ew', padx=6)
        bf = ttk.Frame(frm); bf.grid(row=1 + i, column=2, sticky='e')
        ttk.Button(bf, text='Image...', command=lambda k=k, t=title, p=probe: browse(k, t, p, True)).pack(side='left')
        ttk.Button(bf, text='Folder...', command=lambda k=k, t=title, p=probe: browse(k, t, p, False)).pack(side='left')
    ttk.Label(frm, text='Output folder').grid(row=4, column=0, sticky='w', pady=2)
    ttk.Entry(frm, textvariable=out).grid(row=4, column=1, sticky='ew', padx=6)
    ttk.Button(frm, text='Browse...', command=lambda: out.set(filedialog.askdirectory() or out.get())).grid(row=4, column=2)
    hd = tk.BooleanVar(value=False)
    ttk.Checkbutton(frm, variable=hd, text='PS2 HD textures (PSP-2000/3000/Go or PPSSPP only, not the PSP-1000; both '
                    'co-op players need the HD build)').grid(row=5, column=0, columnspan=3, sticky='w', pady=(8, 0))
    iso = tk.BooleanVar(value=True)
    ttk.Checkbutton(frm, variable=iso, text='Also create an .iso file next to the output folder (for a PSP with custom '
                    'firmware: copy it to the ISO folder of the memory stick)').grid(row=6, column=0, columnspan=3, sticky='w')
    status = tk.StringVar(value='Choose your three discs (images or folders), then press Install.')
    ttk.Label(frm, textvariable=status).grid(row=7, column=0, columnspan=3, sticky='w', pady=(8, 0))
    bar = ttk.Progressbar(frm, maximum=1.0); bar.grid(row=8, column=0, columnspan=3, sticky='ew', pady=4)
    logbox = tk.Text(frm, height=14, wrap='none', state='disabled', font=('Menlo', 11) if mac else ('Consolas', 9))
    logbox.grid(row=9, column=0, columnspan=3, sticky='nsew'); frm.rowconfigure(9, weight=1)
    q = queue.Queue(); state = dict(busy=False)

    def worker(argv):
        import argparse
        try:
            ap = argparse.ArgumentParser()
            for x in ('--lsw2-psp', '--lsw2-ps2', '--lsw1-ps2', '--out', '--work', '--stage', '--until', '--reference'):
                ap.add_argument(x)
            ap.add_argument('--dev', action='store_true'); ap.add_argument('--hd', action='store_true'); ap.add_argument('--iso', action='store_true')
            a = ap.parse_args(argv)
            FB.Build(a, log=lambda m: q.put(('log', m)), progress=lambda f, t: q.put(('prog', f, t))).go()
            q.put(('done', None))
        except FB.BuildError as e:
            q.put(('done', str(e)))
        except Exception as e:
            import traceback
            q.put(('log', traceback.format_exc())); q.put(('done', repr(e)))

    def pump():
        try:
            while True:
                m = q.get_nowait()
                if m[0] == 'log':
                    logbox.configure(state='normal'); logbox.insert('end', m[1] + '\n'); logbox.see('end'); logbox.configure(state='disabled')
                elif m[0] == 'prog':
                    bar['value'] = m[1]; status.set(m[2])
                elif m[0] == 'done':
                    state['busy'] = False; btn.state(['!disabled'])
                    if m[1] is None:
                        bar['value'] = 1.0; status.set('Done: %s' % out.get())
                        messagebox.showinfo('Setup', 'Done.\n\n%s\n\nOpen this folder in PPSSPP (File > Load), or copy it to '
                                                     'a PSP with custom firmware (or copy the .iso next to it to the ISO folder of the memory stick).' % out.get())
                    else:
                        status.set('Failed: see the log.'); messagebox.showerror('Setup', m[1])
        except queue.Empty:
            pass
        root.after(100, pump)

    def start():
        if state['busy']: return
        miss = [t for k, t, _ in DISC_SLOTS if not var[k].get()]
        if miss: messagebox.showerror('Setup', 'Choose: ' + ', '.join(miss)); return
        state['busy'] = True; btn.state(['disabled']); bar['value'] = 0
        argv = ['--lsw2-psp', var['lsw2_psp'].get(), '--lsw2-ps2', var['lsw2_ps2'].get(), '--lsw1-ps2', var['lsw1_ps2'].get(),
                '--out', out.get(), '--work', out.get() + ' (temp)'] + (['--hd'] if hd.get() else []) + (['--iso'] if iso.get() else [])
        threading.Thread(target=worker, args=(argv,), daemon=True).start()

    btn = ttk.Button(frm, text='Install', command=start); btn.grid(row=10, column=2, sticky='e', pady=(8, 0))
    def first_paint():               # Tk 9 on macOS: started from Finder/open (app activated at launch) the window stayed
        root.update_idletasks()      # blank until resized; a one-pixel resize and back draws it (seen 2026-12-12)
        w, h = root.winfo_width(), root.winfo_height()
        root.geometry('%dx%d' % (max(w, root.winfo_reqwidth()) + 1, max(h, root.winfo_reqheight())))
        root.after(60, lambda: root.geometry(''))   # back to Tk's own size (an explicit size would switch its auto-sizing off)
    if mac: root.after(250, first_paint)
    root.after(100, pump); root.mainloop()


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
        sys.exit(full_build.main(a[1:]))
    else:
        gui()


if __name__ == '__main__':
    main()
