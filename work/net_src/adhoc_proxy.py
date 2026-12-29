"""An ad hoc server that behaves badly, for the co-op tests: a proxy in front of a real one (TCP, one port).

  python adhoc_proxy.py LISTEN_PORT SERVER_PORT MODE_FILE

MODE_FILE is read all the time; its text is one of
  pass        everything goes through
  late S      what the server sends reaches the console S seconds later
  mute        the console's connection is taken, nothing ever comes back
  refuse      nobody listens: connections are refused at once, those that exist are closed
(A server that does not even answer the connection request: give the consoles an address nobody has, 192.0.2.1.)
Prints every connection with its time."""
import socket, sys, threading, time
PORT, SERVER, FILE = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
T0 = time.time(); conns = set()


def mode():
    try: m = open(FILE).read().split()
    except OSError: m = []
    return m or ['pass']


def say(*a): print('%.1f' % (time.time() - T0), *a, flush=True)


def close(s):
    try: s.shutdown(socket.SHUT_RDWR)
    except OSError: pass
    s.close()


def pipe(a, b, back):
    q = []; done = [False]

    def send():
        while not done[0] or q:
            if q and q[0][0] <= time.time() and mode()[0] != 'mute':
                try: b.sendall(q.pop(0)[1])
                except OSError: return
            else: time.sleep(0.005)
        close(b)
    if back: threading.Thread(target=send, daemon=True).start()
    while True:
        try: d = a.recv(65536)
        except OSError: d = b''
        if not d: break
        if back: m = mode(); q.append((time.time() + (float(m[1]) if m[0] == 'late' else 0), d))
        else:
            try: b.sendall(d)
            except OSError: break
    done[0] = True
    if not back: close(b)


def serve(c):
    conns.add(c); say('connection', mode())
    try: s = socket.create_connection(('127.0.0.1', SERVER), 5)
    except OSError as x: say('server:', x); close(c); return
    s.settimeout(None); conns.add(s)
    for x in (c, s): x.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    threading.Thread(target=pipe, args=(s, c, True), daemon=True).start(); pipe(c, s, False)


def main():
    l = None
    while True:
        refuse = mode()[0] == 'refuse'
        if refuse and l:
            say('refuse'); l.close(); l = None
            for c in list(conns): close(c)
            conns.clear()
        if not refuse and not l:
            l = socket.socket(); l.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); l.bind(('127.0.0.1', PORT)); l.listen(64); l.settimeout(0.05)
        if not l: time.sleep(0.05); continue
        try: c, _ = l.accept()
        except socket.timeout: continue
        c.settimeout(None); threading.Thread(target=serve, args=(c,), daemon=True).start()


if __name__ == '__main__': main()
