"""each(fn, jobs, n): run fn(job) in n processes and yield the results as they come, like Pool.imap_unordered.

multiprocessing.Pool replaces a worker that dies (out of memory, a crash in the C library, killed by a virus scanner) without
a word and then waits for its result for ever. Here the jobs without a result are started again with half as many
processes; when even a single process dies, RuntimeError names its job. The processes end by themselves when the one that started
them is gone. stop(): each() ends with an error after the jobs that are running, for a program that is closing."""
import os, threading

_stop = threading.Event()


def stop(): _stop.set()


def _follow():
    """in each worker: ends it as soon as its parent has (a ProcessPoolExecutor's would wait for ever, with the build's output still open)"""
    from multiprocessing import connection, parent_process
    p = parent_process()
    if p: threading.Thread(target=lambda: (connection.wait([p.sentinel]), os._exit(1)), daemon=True).start()


def each(fn, jobs, n=None, log=print, name=lambda job: '%.200s' % (job,)):
    """name(job): how an error calls a job"""
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from concurrent.futures.process import BrokenProcessPool
    left = dict(enumerate(jobs)); n = max(1, min(n or os.cpu_count() or 1, len(left), 61))      # 61: Windows' limit
    while left:
        if _stop.is_set(): raise RuntimeError('stopped')
        ex = ProcessPoolExecutor(n, initializer=_follow)
        try:
            broken = False; todo = list(left)
            # one worker: job by job, so that the one it dies on is known
            for part in ([todo] if n > 1 else [[i] for i in todo]):
                try: fs = {ex.submit(fn, left[i]): i for i in part}
                except BrokenProcessPool: broken = True; break
                for f in as_completed(list(fs)):
                    i = fs.pop(f)
                    try: r = f.result()
                    except BrokenProcessPool: broken = True; continue
                    del left[i], f
                    if _stop.is_set(): raise RuntimeError('stopped')
                    yield r
                if broken: break
        except BaseException:
            ex.shutdown(wait=False, cancel_futures=True); raise
        ex.shutdown()
        if _stop.is_set(): raise RuntimeError('stopped')
        if broken and n == 1:
            raise RuntimeError('a process of the build stopped unexpectedly, perhaps for lack of memory (its job: %s)' % name(left[min(left)]))
        if broken:
            n = max(1, n // 2)
            log('  a process of the build stopped unexpectedly: %d jobs again, %d at a time' % (len(left), n), flush=True)
