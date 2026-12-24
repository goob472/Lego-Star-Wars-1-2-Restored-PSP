"""net_relay.py - TEST TOOL: an ad-hoc server for PPSSPP that puts itself between the two players, so the network between
two emulators on one PC can be given a delay, jitter and loss, and every datagram is timed on the PC's clock.

Each emulator gets the other one's address as 127.0.0.1<n>, where this program listens: a datagram for player n arrives on
127.0.0.1<n>, waits as the link says and goes on to player n's own address from 127.0.0.1<other>.  The game and its
timing are untouched (net_lagsim.c, the older way, lets datagrams go only when the game polls the network, once per frame).

    r = Relay(); r.start()                      server on 127.0.0.9 (ini: [Network] proAdhocServer = 127.0.0.9)
    r.link(delay=35, jitter=10, loss=0.01)      one way, both directions; ms, ms, fraction
    r.trace                                     (direction, time in, time out or None = lost, bytes, first 32 bytes)
"""
import ctypes, heapq, random, select, socket, struct, threading, time
SERVER = '127.0.0.9'; TCP = 27312; clock = time.perf_counter


class Relay:
    def __init__(self, ports=(11024,), seed=1):
        self.seed = seed; self.ports, self.rnd, self.trace, self.clients, self.on = ports, random.Random(seed), [], {}, True
        self.lock = threading.Lock(); self.heap = []; self.seq = 0; self.keep = False
        self.link()
        self.udp = {}
        for n in (1, 2):
            for p in ports:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(('127.0.0.%d' % (10 + n), p)); s.setblocking(False)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
                try: s.ioctl(0x9800000C, False)          # SIO_UDP_CONNRESET off: a closed player must not raise here
                except (OSError, ValueError, AttributeError): pass
                self.udp[n, p] = s

    def link(self, delay=0, jitter=0, loss=0.0, burst=0.0, burst_ms=0, spike=0.0, spike_ms=0):
        """burst: how often a second everything of the next burst_ms is lost (Wi-Fi fades); spike: how often a second the link
        holds everything for spike_ms, then lets it go at once (bufferbloat).  Both come at times that depend on nothing but the
        link and the direction: per datagram, a build that sends twice as many would meet twice as many"""
        self.p = dict(delay=delay / 1e3, jitter=jitter / 1e3, loss=loss, burst=burst, burst_s=burst_ms / 1e3, spike=spike, spike_s=spike_ms / 1e3)
        self.rnd.seed(self.seed); self.dead = {1: 0, 2: 0}; self.held = {1: 0, 2: 0}; self.ev = {}; t = clock()
        for n in (1, 2):
            for i, (what, rate) in enumerate((('burst', burst), ('spike', spike))):
                if rate: e = random.Random(1000 * self.seed + 100 * n + i); self.ev[n, what] = [t + e.expovariate(rate), e, rate]

    def start(self):
        ctypes.windll.winmm.timeBeginPeriod(1)
        self.srv = socket.socket(); self.srv.bind((SERVER, TCP)); self.srv.listen(4)
        for f in (self._server, self._udp): threading.Thread(target=f, daemon=True).start()
        return self

    def stop(self):
        self.on = False; time.sleep(0.05); self.srv.close()
        for s in self.udp.values(): s.close()

    # -------------------------------------------------------- UDP
    def _udp(self):
        socks = {s: k for k, s in self.udp.items()}
        while self.on:
            now = clock(); wait = 0.02
            while self.heap and self.heap[0][0] <= now:
                _, _, n, p, data, rec = heapq.heappop(self.heap)
                c = self.clients.get(n)
                if c:
                    try: self.udp[3 - n, p].sendto(data, (c, p))
                    except OSError: pass
                rec[2] = clock()
            if self.heap: wait = max(0.0, min(wait, self.heap[0][0] - now))
            try: r = select.select(list(socks), [], [], 0 if wait < 0.002 else wait - 0.0015)[0]
            except (OSError, ValueError): return
            for s in r:
                n, p = socks[s]
                while True:
                    try: data, src = s.recvfrom(4096)
                    except OSError: break
                    now = clock(); q = self.p; rec = [n, now, None, len(data), data[:32]]
                    if self.keep: self.trace.append(rec)
                    for what, until, secs in (('burst', self.dead, q['burst_s']), ('spike', self.held, q['spike_s'])):
                        e = self.ev.get((n, what))
                        while e and e[0] <= now: until[n] = e[0] + secs; e[0] += e[1].expovariate(e[2])
                    if now < self.dead[n] or self.rnd.random() < q['loss']: continue
                    due = max(now + q['delay'] + self.rnd.uniform(-q['jitter'], q['jitter']), self.held[n])
                    self.seq += 1; heapq.heappush(self.heap, (due, self.seq, n, p, data, rec))

    # -------------------------------------------------------- the ad-hoc server (PPSSPP proAdhocServer.h)
    def _server(self):
        while self.on:
            try: c, a = self.srv.accept()
            except OSError: return
            threading.Thread(target=self._client, args=(c, a[0]), daemon=True).start()

    def _client(self, c, ip):
        n = int(ip.split('.')[-1]); n = n if n in (1, 2) else 2; self.clients[n] = ip; me = dict(sock=c, group=None); buf = b''
        with self.lock: self.users = {**getattr(self, 'users', {}), n: me}
        alias = lambda k: socket.inet_aton('127.0.0.%d' % (10 + k))
        SIZE = {0: 1, 1: 144, 2: 9, 3: 1, 4: 1, 7: 65}
        try:
            while self.on:
                d = c.recv(4096)
                if not d: break
                buf += d
                while buf and len(buf) >= SIZE.get(buf[0], 1):
                    op, m, buf = buf[0], buf[:SIZE.get(buf[0], 1)], buf[SIZE.get(buf[0], 1):]
                    with self.lock:
                        o = self.users.get(3 - n)
                        if op == 1: me['mac'], me['name'] = m[1:7], m[7:135]
                        elif op == 2:
                            me['group'] = m[1:9]; boss = me['mac']
                            if o and o['group'] == me['group']:
                                o['sock'].sendall(b'\2' + me['name'] + me['mac'] + alias(n)); boss = o['mac']
                                c.sendall(b'\2' + o['name'] + o['mac'] + alias(3 - n))
                            c.sendall(b'\6' + boss)
                        elif op == 3:
                            if o and me['group'] and o['group'] == me['group']: o['sock'].sendall(b'\3' + alias(n))
                            me['group'] = None
                        elif op == 4: c.sendall((b'\4' + o['group'] + o['mac'] if o and o['group'] else b'') + b'\5')
        except OSError: pass
        with self.lock:
            if self.users.get(n) is me: del self.users[n]
            o = self.users.get(3 - n)
            if o and me['group'] and o['group'] == me['group']:
                try: o['sock'].sendall(b'\3' + alias(n))
                except OSError: pass
        c.close()


if __name__ == '__main__':                       # self test: two sockets as players
    r = Relay().start(); r.keep = True; r.link(delay=20, jitter=5); r.clients = {1: '127.0.0.1', 2: '127.0.0.2'}
    a, b = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in 'ab']; a.bind(('127.0.0.1', 11024)); b.bind(('127.0.0.2', 11024)); b.settimeout(1)
    for i in range(50): a.sendto(b'x' * 60, ('127.0.0.12', 11024)); time.sleep(0.01)
    for i in range(50): assert b.recvfrom(100)[1][0] == '127.0.0.11'
    d = [1e3 * (t[2] - t[1]) for t in r.trace]; print('delay ms: min %.1f mean %.1f max %.1f' % (min(d), sum(d) / 50, max(d)))
