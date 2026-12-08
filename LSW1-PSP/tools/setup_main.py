"""Setup.exe entry point (PyInstaller): a small window around lsw1_setup.Setup.

The same executable also runs the bundled build tools: `Setup.exe <tool>.py args...` runs that tool module as
__main__ (the build scripts start each other that way through sys.executable), and multiprocessing workers come
back in through freeze_support(). `Setup.exe --cli ...` runs lsw1_setup's command line without the window."""
import multiprocessing
import os
import queue
import runpy
import subprocess
import sys
import threading


def run_tool():
    """Errors go to stderr (Setup's log) with exit code 1: a windowed PyInstaller app would otherwise show an
    'Unhandled exception' dialog for every failing tool or worker."""
    name = os.path.basename(sys.argv[1])[:-3]
    sys.argv = sys.argv[1:]
    try:
        runpy.run_module(name, run_name='__main__', alter_sys=True)
    except SystemExit:
        raise
    except BaseException:
        import traceback
        try:
            traceback.print_exc(); sys.stderr.flush()
        except Exception:
            pass
        os._exit(1)
    try:
        sys.stdout.flush()
    except Exception:                                   # reader went away (closed pipe): nothing left to say
        try: sys.stdout = open(os.devnull, 'w')
        except Exception: pass


def gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    import lsw1_setup as S
    from iso9660 import ISO

    root = tk.Tk()
    root.title('LEGO Star Wars for PSP - Setup %s' % S.VERSION)
    root.minsize(640, 480)
    try: root.iconbitmap(S.resource('assets', 'setup.ico'))
    except Exception: pass
    frm = ttk.Frame(root, padding=12); frm.pack(fill='both', expand=True)
    frm.columnconfigure(1, weight=1)

    ttk.Label(frm, text='Builds LSW1_PSP.iso from your own discs. Nothing is downloaded; no game data is included.',
              wraplength=600).grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 10))

    slots = [('psp', 'LSW2 PSP ISO', True), ('ps2', 'LSW1 PS2 ISO', True), ('lsw2ps2', 'LSW2 PS2 ISO (optional)', False)]
    var = {k: tk.StringVar() for k, _, _ in slots}
    out = tk.StringVar(value=os.path.join(os.path.dirname(os.path.abspath(sys.executable)), 'LSW1_PSP.iso'))

    def identify(path):
        """Which disc slot this ISO belongs in (by its contents), or None."""
        try:
            with ISO(path) as iso:
                for k, d in S.DISCS.items():
                    try: iso.entry(d['probe']); return k
                    except FileNotFoundError: pass
        except Exception:
            return None

    def browse(slot):
        p = filedialog.askopenfilename(title=S.DISCS[slot]['title'],
                                       filetypes=[('Disc images', '*.iso'), ('All files', '*.*')])
        if not p: return
        k = identify(p)
        if k is None:
            messagebox.showerror('Setup', '%s is not one of the supported discs.' % os.path.basename(p)); return
        if k != slot:
            messagebox.showinfo('Setup', 'That is %s; it was put in its own slot.' % S.DISCS[k]['title'])
        var[k].set(os.path.normpath(p))

    for i, (k, label, _) in enumerate(slots):
        ttk.Label(frm, text=label).grid(row=1 + i, column=0, sticky='w', pady=2)
        ttk.Entry(frm, textvariable=var[k]).grid(row=1 + i, column=1, sticky='ew', padx=6)
        ttk.Button(frm, text='Browse...', command=lambda k=k: browse(k)).grid(row=1 + i, column=2)
    ttk.Label(frm, text='Output ISO').grid(row=4, column=0, sticky='w', pady=2)
    ttk.Entry(frm, textvariable=out).grid(row=4, column=1, sticky='ew', padx=6)

    def browse_out():
        p = filedialog.asksaveasfilename(defaultextension='.iso', initialfile='LSW1_PSP.iso',
                                         filetypes=[('Disc images', '*.iso')])
        if p: out.set(os.path.normpath(p))
    ttk.Button(frm, text='Browse...', command=browse_out).grid(row=4, column=2)

    ttk.Label(frm, text='The LSW2 PS2 disc is optional: with it, three characters (Bob, Padme, Mawhonic) use '
                        'skeletons that match their animations better.', wraplength=600,
              foreground='#555').grid(row=5, column=0, columnspan=3, sticky='w', pady=(4, 8))

    status = tk.StringVar(value='Choose your discs, then press Build.')
    ttk.Label(frm, textvariable=status).grid(row=6, column=0, columnspan=3, sticky='w')
    bar = ttk.Progressbar(frm, maximum=1.0); bar.grid(row=7, column=0, columnspan=3, sticky='ew', pady=4)
    logbox = tk.Text(frm, height=12, wrap='none', state='disabled', font=('Consolas', 9))
    logbox.grid(row=8, column=0, columnspan=3, sticky='nsew', pady=4); frm.rowconfigure(8, weight=1)
    btns = ttk.Frame(frm); btns.grid(row=9, column=0, columnspan=3, sticky='e')

    q = queue.Queue()
    state = dict(busy=False)

    def log(m, quiet=False):
        q.put(('log', m))

    def progress(frac, text=''):
        q.put(('prog', frac, text))

    def worker(args):
        try:
            S.Setup(*args, log=log, progress=progress).run()
            q.put(('done', None))
        except S.SetupError as e:
            q.put(('done', str(e)))
        except Exception as e:                       # unexpected: keep the traceback in the log
            import traceback
            q.put(('log', traceback.format_exc())); q.put(('done', repr(e)))

    def pump():
        try:
            while True:
                m = q.get_nowait()
                if m[0] == 'log':
                    logbox.configure(state='normal'); logbox.insert('end', m[1] + '\n'); logbox.see('end')
                    logbox.configure(state='disabled')
                elif m[0] == 'prog':
                    bar['value'] = m[1]
                    if m[2]: status.set(m[2])
                elif m[0] == 'done':
                    state['busy'] = False; build_btn.state(['!disabled'])
                    if m[1] is None:
                        bar['value'] = 1.0; status.set('READY: %s' % out.get())
                        messagebox.showinfo('Setup', 'Done.\n\n%s\n\nCopy it to the ISO folder of your memory stick '
                                                     '(custom firmware) or open it in PPSSPP.' % out.get())
                    else:
                        status.set('Failed: see the log.')
                        messagebox.showerror('Setup', m[1])
        except queue.Empty:
            pass
        root.after(100, pump)

    def start():
        if state['busy']: return
        missing = [label for k, label, req in slots if req and not var[k].get()]
        if missing:
            messagebox.showerror('Setup', 'Choose: ' + ', '.join(missing)); return
        state['busy'] = True; build_btn.state(['disabled']); bar['value'] = 0
        args = (var['psp'].get(), var['ps2'].get(), var['lsw2ps2'].get() or None, out.get())
        threading.Thread(target=worker, args=(args,), daemon=True).start()

    def install_ffmpeg():
        if not messagebox.askyesno('Setup', 'Install FFmpeg with Windows Package Manager (winget)?\n\nA console '
                                            'window opens; follow its prompts, then come back and press Build.'):
            return
        try:
            subprocess.Popen(['winget', 'install', '--id', 'Gyan.FFmpeg', '-e'],
                             creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
        except FileNotFoundError:
            messagebox.showerror('Setup', 'winget is not available. Download FFmpeg from ffmpeg.org and put '
                                          'ffmpeg.exe next to Setup.exe.')

    ttk.Button(btns, text='Install FFmpeg...', command=install_ffmpeg).pack(side='left', padx=4)
    build_btn = ttk.Button(btns, text='Build', command=start); build_btn.pack(side='left', padx=4)

    # pre-fill: discs lying next to Setup.exe
    here = os.path.dirname(os.path.abspath(sys.executable))
    try:
        for f in sorted(os.listdir(here)):
            if f.lower().endswith('.iso') and f.lower() != 'lsw1_psp.iso':
                k = identify(os.path.join(here, f))
                if k and not var[k].get(): var[k].set(os.path.join(here, f))
    except OSError:
        pass

    root.after(100, pump)
    root.mainloop()


def no_console_windows():
    """Setup.exe is a windowed app, so every console program the build starts (atracdenc and FFmpeg for the audio,
    many at a time) would open its own terminal window. Start all child processes with CREATE_NO_WINDOW."""
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        return
    init = subprocess.Popen.__init__

    def popen_init(self, *a, **k):
        fl = k.get('creationflags', 0)
        if len(a) < 14 and not fl & 0x18:   # not positional, not CREATE_NEW_CONSOLE / DETACHED_PROCESS (winget)
            k['creationflags'] = fl | 0x08000000   # CREATE_NO_WINDOW
        init(self, *a, **k)
    subprocess.Popen.__init__ = popen_init


def main():
    no_console_windows()
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1].endswith('.py'):
        run_tool()
    elif len(sys.argv) > 1 and sys.argv[1] == '--cli':
        import lsw1_setup
        sys.exit(lsw1_setup.main(sys.argv[2:]))
    else:
        gui()


if __name__ == '__main__':
    main()
