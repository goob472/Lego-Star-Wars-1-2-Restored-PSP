"""Two-player ad-hoc test harness for LEGO Star Wars II (PSP) on PPSSPP.

Runs two PPSSPP instances from work/harness/PPSSPP (a separate copy, so the main
PPSSPP config is untouched) with a local ad-hoc server, and drives/watches them
through PPSSPP's WebSocket debugger API.

Usage (run with tools/venv/Scripts/python.exe):
  coop.py launch [GAME_DIR]        start both players (default: the PSP game folder)
  coop.py status                   game status of both players
  coop.py shot [label]             screenshot both players into work/harness/shots
  coop.py press P BUTTON [frames]  P = 1, 2 or both; BUTTON = cross, circle, square,
                                   triangle, start, select, up, down, left, right, l, r
  coop.py walk P X Y SECONDS       hold the analog stick (X/Y in -1..1)
  coop.py run STEPS.json           run a list of steps (see steps/ for examples)
  coop.py watch SECONDS            watch both for crashes, exceptions and error logs
  coop.py kill                     close both players

Every command appends to work/harness/harness.log. A crash, CPU/memory exception,
stopped process or hung window is reported as FAIL and the command exits with 1.
"""
import base64, json, os, subprocess, sys, time
import killmine

import websocket

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HDIR = os.path.join(ROOT, "work", "harness")
EXE = os.path.join(HDIR, "PPSSPP", "PPSSPPWindows64.exe")
SESSION = os.path.join(HDIR, "session.json")
LOG = os.path.join(HDIR, "harness.log")
SHOTS = os.path.join(HDIR, "shots")
DEFAULT_GAME = os.path.join(ROOT, "LEGO Star Wars II - PSP")

failures = []


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fail(msg):
    failures.append(msg)
    log("FAIL " + msg)


def ps(cmd):
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                          capture_output=True, text=True).stdout.strip()


def listen_ports(pid):
    out = ps(f"Get-NetTCPConnection -State Listen -OwningProcess {pid} -ErrorAction SilentlyContinue"
             " | Select-Object -ExpandProperty LocalPort")
    return [int(x) for x in out.split()] if out else []


def proc_state(pid):
    out = ps(f"$p=Get-Process -Id {pid} -ErrorAction SilentlyContinue; if($p){{$p.Responding}}else{{'gone'}}")
    return out  # True / False / gone


class Player:
    def __init__(self, n, pid, port):
        self.n, self.pid, self.port = n, pid, port
        self.ws = websocket.create_connection(f"ws://127.0.0.1:{port}/debugger", timeout=10)
        self.ticket = 0
        self.pausing = False

    def call(self, event, **params):
        """Send a request and return its reply; other events seen meanwhile are checked for trouble."""
        self.ticket += 1
        t = str(self.ticket)
        self.ws.send(json.dumps(dict(event=event, ticket=t, **params)))
        while True:
            msg = json.loads(self.ws.recv())
            # cpu.stepping / cpu.resume answer with an untagged broadcast of the same name
            if msg.get("ticket") == t or (event in ("cpu.stepping", "cpu.resume") and msg.get("event") == event):
                if msg.get("event") == "error":
                    raise RuntimeError(f"P{self.n} {event}: {msg.get('message')}")
                return msg
            self.check_event(msg)

    def check_event(self, msg):
        ev = msg.get("event", "")
        if ev in ("cpu.exception", "memory.exception", "cpu.assert"):
            fail(f"P{self.n} {ev}: {json.dumps(msg)[:400]}")
        elif ev == "cpu.stepping" and not self.pausing:
            fail(f"P{self.n} emulator stopped the CPU (crash/breakpoint): {json.dumps(msg)[:300]}")
        elif ev == "log" and msg.get("level", 99) <= 2:  # 1 = error, 2 = warning
            log(f"P{self.n} log[{msg.get('level')}] {msg.get('channel')}: {str(msg.get('message')).strip()[:200]}")

    def drain(self, seconds):
        end = time.time() + seconds
        self.ws.settimeout(0.2)
        try:
            while time.time() < end:
                try:
                    self.check_event(json.loads(self.ws.recv()))
                except websocket.WebSocketTimeoutException:
                    pass
        finally:
            self.ws.settimeout(10)

    def health(self):
        st = proc_state(self.pid)
        if st == "gone":
            fail(f"P{self.n} emulator process exited")
            return False
        if st == "False":
            fail(f"P{self.n} window not responding")
        s = self.call("game.status")
        cpu = self.call("cpu.status")
        if not s.get("game"):
            fail(f"P{self.n} no game running")
        if cpu.get("stepping") and not self.pausing:
            fail(f"P{self.n} CPU is stopped at pc={cpu.get('pc')}")
        # PPSSPP's "Game crashed" screen raises no debugger event: the emulated CPU just stops
        # advancing. Sample the tick counter twice; no progress while not paused = crash/hang.
        if not cpu.get("stepping") and not s.get("paused"):
            time.sleep(0.5)
            cpu2 = self.call("cpu.status")
            if cpu2.get("ticks") == cpu.get("ticks"):
                fail(f"P{self.n} emulated CPU not advancing (crash screen or hang) at pc={hex(cpu2.get('pc', 0))}")
        return True

    def press(self, button, frames=6):
        self.call("input.buttons.press", button=button, duration=int(frames))

    def stick(self, x, y):
        self.call("input.analog.send", stick="left", x=float(x), y=float(y))

    def shot(self, label):
        """Capture the emulator window (no pause needed)."""
        os.makedirs(SHOTS, exist_ok=True)
        path = os.path.join(SHOTS, f"{time.strftime('%H%M%S')}_{label}_p{self.n}.png")
        win_capture(self.pid, path)
        return path


def win_capture(pid, path):
    # PrintWindow with PW_RENDERFULLCONTENT captures the GPU-drawn client area even if covered.
    script = (
        "Add-Type -AssemblyName System.Drawing;"
        "Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;"
        "public class W{[DllImport(\"user32.dll\")]public static extern bool PrintWindow(IntPtr h,IntPtr dc,uint f);"
        "[DllImport(\"user32.dll\")]public static extern bool GetClientRect(IntPtr h,out RECT r);"
        "[DllImport(\"user32.dll\")]public static extern bool SetProcessDPIAware();"
        "public struct RECT{public int L,T,R,B;}}';[W]::SetProcessDPIAware()|Out-Null;"
        f"$h=(Get-Process -Id {pid}).MainWindowHandle;$r=New-Object W+RECT;[W]::GetClientRect($h,[ref]$r)|Out-Null;"
        "$b=New-Object System.Drawing.Bitmap ([Math]::Max(1,$r.R)),([Math]::Max(1,$r.B));"
        "$g=[System.Drawing.Graphics]::FromImage($b);$dc=$g.GetHdc();[W]::PrintWindow($h,$dc,3)|Out-Null;"
        # save at 960px wide: plenty to read the screen, much smaller to look at
        f"$g.ReleaseHdc($dc);$s=New-Object System.Drawing.Bitmap $b,960,([int](960*$b.Height/$b.Width));$s.Save('{path}');"
    )
    ps(script)


def load_players():
    with open(SESSION) as f:
        s = json.load(f)
    return [Player(p["n"], p["pid"], p["port"]) for p in s["players"]]


def pick(players, which):
    return players if which == "both" else [players[int(which) - 1]]


def launch(game):
    players = []
    for n in range(1, int(os.environ.get("COOP_PLAYERS", "2")) + 1):  # COOP_PLAYERS=1 for single-client tests
        cfg = os.path.join(HDIR, f"p{n}.ini")
        exe = EXE if n == 1 else os.path.join(HDIR, "PPSSPP2", "PPSSPPWindows64.exe")  # P2 has its own copy: own MAC/nickname, no server
        p = subprocess.Popen([exe, f"--appendconfig={cfg}", "--windowed", game]); killmine.own(p.pid)
        port = None
        want = 45000 + n  # set by RemoteISOPort in pN.ini
        for _ in range(60):
            time.sleep(1)
            if want in listen_ports(p.pid):
                port = want
                break
        if not port:
            fail(f"P{n} debugger port not found")
            return
        players.append(dict(n=n, pid=p.pid, port=port))
        log(f"P{n} started pid={p.pid} debugger port={port}")
        time.sleep(3)  # let player 1 bring up the ad-hoc server first
    with open(SESSION, "w") as f:
        json.dump(dict(game=game, players=players), f, indent=1)


def run_steps(players, steps):
    """steps: list of {"do": press|walk|wait|shot|check, "p": "1"|"2"|"both", ...}"""
    for i, st in enumerate(steps):
        do, who = st["do"], pick(players, str(st.get("p", "both")))
        if do == "press":
            for pl in who:
                pl.press(st["button"], st.get("frames", 6))
            time.sleep(st.get("after", 0.5))
        elif do == "walk":
            for pl in who:
                pl.stick(st["x"], st["y"])
            time.sleep(st["seconds"])
            for pl in who:
                pl.stick(0, 0)
        elif do == "wait":
            for pl in players:
                pl.drain(st["seconds"] / len(players))
        elif do == "shot":
            for pl in who:
                log(f"shot {pl.shot(st.get('label', f'step{i}'))}")
        elif do == "check":
            for pl in players:
                pl.health()
        if st.get("note"):
            log(f"step {i}: {st['note']}")


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    cmd = a[0]
    if cmd == "launch":
        launch(a[1] if len(a) > 1 else DEFAULT_GAME)
    elif cmd == "kill":
        for p in json.load(open(SESSION))["players"]:
            ps(f"Stop-Process -Id {p['pid']} -ErrorAction SilentlyContinue")
        log("both players closed")
    else:
        players = load_players()
        if cmd == "status":
            for pl in players:
                if pl.health():
                    log(f"P{pl.n} {json.dumps(pl.call('game.status'))}")
        elif cmd == "shot":
            for pl in players:
                log(f"shot {pl.shot(a[1] if len(a) > 1 else 'shot')}")
        elif cmd == "press":
            for pl in pick(players, a[1]):
                pl.press(a[2], a[3] if len(a) > 3 else 6)
        elif cmd == "walk":
            run_steps(players, [dict(do="walk", p=a[1], x=a[2], y=a[3], seconds=float(a[4]))])
        elif cmd == "run":
            run_steps(players, json.load(open(a[1])))
        elif cmd == "watch":
            secs = float(a[1])
            end = time.time() + secs
            while time.time() < end:
                for pl in players:
                    pl.drain(1)
                    pl.health()
            log(f"watched {secs:.0f}s")
    if failures:
        log(f"RESULT: {len(failures)} problem(s)")
        sys.exit(1)


if __name__ == "__main__":
    main()
