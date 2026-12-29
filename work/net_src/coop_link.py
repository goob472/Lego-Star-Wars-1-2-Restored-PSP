"""coop_link.py LINKFILE FRAMELOG [LISTEN SERVER]: puts a slow link between two PPSSPP that use a relay server on this computer
(ports 27313 -> 27323, UDP and TCP).  LINKFILE is read all the time: "ms jitter loss", one way, half of it before and half behind the
relay; loss is for datagrams only, and PPSSPP talks to the relay by TCP: for lost datagrams of the game set AdhocSimLossPercent (and AdhocSimDelayMs,
AdhocSimJitterMs) in both PPSSPP's [Network].  Every frame a console starts goes out in a datagram of net_stream.c: its time on this computer's clock is written to FRAMELOG
("seconds connection frame"), so frame times and lag do not depend on the game's own clock (coop_feel.py)."""
import asyncio, random, struct, sys, time
LINK, LOG = sys.argv[1], open(sys.argv[2], 'w', buffering=1); PORT, SERVER = [int(x) for x in sys.argv[3:5]] or (27313, 27323)
HOST = '127.0.0.1'; D = [0.0, 0.0, 0.0]; top = {}


def load():
    try: v = [float(x) for x in open(LINK).read().split()]; D[:] = (v + [0, 0, 0])[:3]
    except (OSError, ValueError): pass


def due(): return max(0, (D[0] + random.uniform(-D[1], D[1])) / 2000)


def note(who, d):
    i = d.find(b'LSN')                 # LSN2 to 0.7.3, LSN3: the fields read here are at the same places
    while i >= 0 and i + 22 <= len(d):
        n = d[i + 6]; k = struct.unpack_from('<I', d, i + 8)[0] + n - 1
        if d[i + 3] in b'23' and n and (k > top.get(who, -1) or k < top[who] - 200): top[who] = k; LOG.write('%.5f %s %d\n' % (time.time(), who, k))
        i = d.find(b'LSN', i + 22)


class Up(asyncio.DatagramProtocol):
    def __init__(self, front, addr): self.f, self.a = front, addr
    def datagram_received(self, d, _): asyncio.get_running_loop().call_later(due(), self.f.sendto, d, self.a)


class Down(asyncio.DatagramProtocol):
    def __init__(self): self.m, self.q = {}, {}
    def connection_made(self, t): self.t = t
    def datagram_received(self, d, a):
        loop = asyncio.get_running_loop(); note('u%d' % a[1], d)
        if a not in self.m:
            self.m[a] = None; self.q[a] = []

            async def make():
                t, _ = await loop.create_datagram_endpoint(lambda: Up(self.t, a), remote_addr=(HOST, SERVER)); self.m[a] = t
                for x in self.q.pop(a): t.sendto(x)
            loop.create_task(make())
        if D[2] and random.random() < D[2]: return
        if self.m[a] is None: self.q[a].append(d)
        else: loop.call_later(due(), self.m[a].sendto, d)


async def pipe(r, w, who=None):
    loop = asyncio.get_running_loop(); last = 0
    try:
        while True:
            b = await r.read(65536)
            if not b: break
            if who: note(who, b)
            last = max(last, loop.time() + due()); loop.call_at(last, w.write, b)
    except OSError: pass
    w.close()


async def tcp(r, w):
    r2, w2 = await asyncio.open_connection(HOST, SERVER); await asyncio.gather(pipe(r, w2, 't%d' % w.get_extra_info('peername')[1]), pipe(r2, w))


async def main():
    await asyncio.get_running_loop().create_datagram_endpoint(Down, local_addr=(HOST, PORT)); await asyncio.start_server(tcp, HOST, PORT)
    while True: load(); await asyncio.sleep(0.2)


if __name__ == '__main__': asyncio.run(main())
