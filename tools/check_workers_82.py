#!/usr/bin/env python
"""Issue #82: a build process that dies must not hang the build (LSW1-PSP/tools/workers.py). About 15 seconds.
Also run by the packaged Setup:  Setup check_workers_82.py"""
import multiprocessing, os, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.join(os.path.dirname(HERE), 'LSW1-PSP', 'tools'),) if os.path.isdir(p)]
import workers                                                          # noqa: E402


def job(j):
    kind, i, mark = j
    if kind == 'always' and i == 7: os._exit(9)                         # this job kills its process every time
    if kind == 'once' and i in (3, 11):
        try: os.close(os.open('%s%d' % (mark, i), os.O_CREAT | os.O_EXCL)); os._exit(9)
        except FileExistsError: pass
    if kind == 'raise' and i == 5: raise ValueError('job 5')
    time.sleep(0.01); return i * i


def parent(mark):
    """(a process of its own) two workers that would run for minutes; the test kills it"""
    for _ in workers.each(slow, [(mark, i) for i in range(2)], 2): pass


def slow(j):
    with open('%s%d.part' % j, 'w') as f: f.write(str(os.getpid()))
    os.rename('%s%d.part' % j, '%s%d' % j); time.sleep(300)


def nap(i): time.sleep(.05); return i


def alive(pid):
    if os.name == 'nt': return str(pid) in subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid], capture_output=True, text=True).stdout
    return bool(subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True).stdout.strip(' Z\n+'))


def main():
    if len(sys.argv) > 2 and sys.argv[1] == 'parent': return parent(sys.argv[2])
    bad = 0; quiet = lambda *a, **k: None

    def check(what, ok, note=''):
        nonlocal bad; bad += not ok; print('%s %s %s' % ('ok  ' if ok else 'FAIL', what, note), flush=True)
    with tempfile.TemporaryDirectory() as d:
        run = lambda kind, n: list(workers.each(job, [(kind, i, os.path.join(d, 'x%d_' % n)) for i in range(20)], n, log=quiet))
        want = sorted(i * i for i in range(20))
        check('all results, once each', sorted(run('fine', 4)) == want)
        check('no jobs', list(workers.each(job, [], 4)) == [])
        for n in (4, 1):
            t = time.time()
            if n > 1: check('two processes die once: every result still comes', sorted(run('once', n)) == want, '%.1f s' % (time.time() - t))
            t = time.time()
            try: run('always', n); check('a job that always kills its process, %d at a time' % n, False, 'no error')
            except RuntimeError as e: check('a job that always kills its process, %d at a time: an error that names it' % n, "'always', 7," in str(e), '%.1f s' % (time.time() - t))
        # the process that started them is killed: its workers must end too, or whoever reads the build's output waits for ever
        mark = os.path.join(d, 'p'); p = subprocess.Popen([sys.executable, os.path.abspath(__file__), 'parent', mark], stdout=subprocess.PIPE); t = time.time()
        while not all(os.path.exists(mark + k) for k in '01') and time.time() - t < 60: time.sleep(.1)
        up = time.time() - t < 60; p.kill(); t = time.time(); end = threading.Thread(target=p.stdout.read, daemon=True); end.start(); end.join(20)
        pids = [int(open(mark + k).read()) for k in '01'] if up else []
        while any(map(alive, pids)) and time.time() - t < 20: time.sleep(.2)
        check('the parent is killed: its processes end too', up and not end.is_alive() and not any(map(alive, pids)), '%.1f s' % (time.time() - t))
        def closing(kill):
            going.wait(60); workers.stop()
            if kill:
                for p in multiprocessing.active_children(): p.kill()
        for kill in (False, True):                       # Setup is closed while they work: stop(), then its processes are ended, or none is found
            going = threading.Event(); th = threading.Thread(target=closing, args=(kill,)); th.start(); t = time.time(); n = 0
            try:
                for _ in workers.each(nap, range(400), 4, log=quiet):
                    n += 1
                    if n == 20: going.set()
                r = 'went on'
            except RuntimeError as e: r = str(e)
            th.join(); check('closing while they work%s: it ends' % (', and killing them' if kill else ''), r == 'stopped' and 20 <= n < 200, '%s after %.1f s, %d of 400 jobs' % (r, time.time() - t, n))
            workers._stop.clear()
        try: run('raise', 4); check('an exception in a job', False)
        except ValueError as e: check('an exception in a job arrives', str(e) == 'job 5')
    try: list(workers.each(job, [('always', 7, 'x' * 500)], 1, log=quiet, name=lambda j: 'number %d' % j[1])); check('a job by its name', False)
    except RuntimeError as e: check('a job by its name', '(its job: number 7)' in str(e))
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL')); sys.exit(bool(bad))


if __name__ == '__main__': main()
