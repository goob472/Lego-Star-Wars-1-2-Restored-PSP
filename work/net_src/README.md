# Ad-hoc co-op network fixes (separate from the Bounty Hunter build)

Written 2026-12-07 from the "LSW2 PSP ad-hoc networking review" report. Nothing in `work/bh_src`, `output\`,
`work/inject/out_bh*` (other than the new `out_bh_net`) or the game folders was changed. **Not live-tested yet.**

## Files
| File | What |
| --- | --- |
| `net_fix.c` | C module (N3 connect watchdog, N5 advert clamp, N6 sync-wait watchdog, N7 ad hoc requests off the drawing thread). Does not use bh.h, only bh_abi.h. |
| `hooks_net.txt` | its 9 `jal` and 1 `wrap` entries (same format as `work/bh_src/hooks_*.txt`; no address overlaps BH). |
| `game_syms_net.txt` | its game symbols (the same lines are in `game_syms_all.txt`). |
| `net_patch.py` | 12 raw instruction patches (N1, N1b, N2, N2b, N4 x7, N4b); checks old bytes, idempotent, like `tools/apply_msfix.py`. |
| `build_net.sh` | Standalone build on the original BOOT.BIN -> `work/inject/out_net`. |
| `build_merged_test.sh` | BH release build + these fixes -> `work/inject/out_bh_net` (merge test; reads work/bh_src only). |

## The fixes
| Id | Where | Change | Default |
| --- | --- | --- | --- |
| N1 | 0x2075f0 | game-level join timeout | 51 -> 601 calls of 0x207554 (~1 per frame; ~10-20 s) |
| N1b | 0xee580 | network manager join-request window | 3000 -> 10000 ms |
| N2 | 0xf100c | reliable resend interval | 35 -> 100 ms |
| N2b | 0x55414 | PDP receive queue (PdpCreate bufsize) | 0x5a4 -> 0x2000 bytes |
| N3 | wrap 0x207574 | stuck adhocctl connect (state 2) -> disconnect + "could not connect" (error 2); stuck disconnect (state 4) -> force idle. Releases the network lock, so HOME > Exit Game works again. In PPSSPP see N7. | 10 s / 5 s |
| N4 | 7 senders in 0x206d14-0x208120 | message pool empty -> skip the send instead of writing through NULL | - |
| N4b | 0xf1824 | reorder buffer full -> drop the packet unacked (sender resends) instead of NULL read/write | - |
| N5 | wrap 0xf0074 | host advert copy clamped to the 128-byte stack buffer | 128 |
| N6 | jal 0x2080a4, 0x2080d8, 0x20838c, 0x2083d4, 0xf6608 | frame input wait / frame-sync barrier / bulk transfer longer than the limit -> "connection lost" (error 3). Tells `net_waiting(ms)` (weak; LSW1 build: the message on the screen) how long the wait has lasted. | 20 s |
| N7 | jal 0x54f60, 0x55180, 0x551dc | PPSSPP only: sceNetAdhocctlInit, Connect and Disconnect are called by a second thread, because PPSSPP lets the caller wait up to 5 s for its ad hoc server. A server is gone after 3 joins it refused or did not take for 5 s, 2 s apart, or when it took a join and did not answer for 30 s. A join keeps HOME > Exit Game waiting for 8 s at most. | 3 / 2 s / 30 s |

Timeouts are `#define`s at the top of `net_fix.c`; the instruction constants are in `net_patch.py`.

Deliberately NOT changed: the "64 unacked messages = peer dead" rule in 0xf0d28. When that queue is full the
network manager silently drops new reliable messages (0xf11f8); in lockstep that would freeze the game with no
error, so the rule is the safety net. N2/N2b make it much harder to reach instead.

Bulk-transfer waits (0x208264) were not capped at first. Since 2026-12-23 they are: the game sends 0x408 and 0x210 bytes that way, at a join,
and when the other console stood still there the first one stood still with it.

## Build results (2026-12-07)
- `sh work/net_src/build_net.sh` -> `RESULT: all checks passed`; `work/inject/out_net/BOOT.BIN` = `EBOOT.BIN`,
  sha256 a631c94c5e59432ae694e55c006e297b6e277ef81f8c9ae49e6251db4cb580e3.
- `sh work/net_src/build_merged_test.sh` (BH release + msfix + net) -> `RESULT: all checks passed`, output in `work/inject/out_bh_net`.

## How to merge into the BH build
1. Add `--src $SRC/../net_src/net_fix.c` to the inject.py line in `work/bh_src/build_bh.sh`.
2. Append `hooks_net.txt` to `hooks_all.txt` and `game_syms_net.txt` to `game_syms_all.txt` (or teach mkall.py about them).
3. After `apply_msfix.py`, add `python work/net_src/net_patch.py $OUT/BOOT.BIN $OUT/EBOOT.BIN`.
`build_merged_test.sh` does exactly this without editing the BH files.

## Test plan (needs two clients; only once the BH single-client testing is done)
1. Normal co-op host/join and a level on both a local ad-hoc server and the relay that failed before.
2. Join with the host's server unreachable: expect "could not connect" after ~10 s instead of a hang; HOME > Exit Game must work.
3. Close one client mid-level: the other should show connection lost after ~20 s (was 30 s) and not crash.
4. Slow link (relay): joining should no longer fail after ~1.7 s.

## Update 2026-12-07 (merged + tested)
- Merged into `work/bh_src/build_bh.sh` (net_fix.c src, hooks_net.txt loop, net_patch.py step; net symbols appended
  to game_syms_all.txt). Release EBOOT sha256 455ef6a5ed77cb71fe772d2b77a2d82ae3283f9e6d5cd7e88104f9b15508c2b0,
  installed in output\ (pre-merge package backed up in output_backup_2026-12-07_before_netfix\).
- N3/N6 are now plain `jal` shims (net_adhoc_poll, net_sleep_watch): no register-file save; N6 reads the clock every
  16th sleep and detects a new wait by the frame / barrier counters (the first version timed waits by gaps and fired
  after 20 s of normal play). Timeouts are #ifndef-overridable (-DNET_SYNC_TIMEOUT_MS=...).
- Tests (two PPSSPP clients, 100% saves): lobby, Han/Greedo seated, BH menu on both, mission 1 to the 3:00 time-out
  and back, mission 2 with both players active, P2 killed mid-mission -> P1 "connection lost" after 20.0 s, no crash.
  Longest normal wait 1.1 s (no delay) / 2.7 s (300 ms RTT).
- Latency: test-only simulator `net_lagsim.c` + `build_lagsim.sh` (-> work/inject/out_bh_lagsim, NEVER ship) delays,
  jitters and drops outgoing PDP packets; `coop_full_test.py SYMS MISSION [kill] [lag=oneway,jitter,loss_permille]`,
  `run_lag_series.sh`. Results: no drops at any profile; frame rate ~42/s no delay, 23.7/s at 35 ms one-way,
  19.5/s with 1% loss, 6.4/s at 150 ms + 3% loss (lockstep: every frame waits for the other console's input).
- Harness caveat: teleporting characters writes memory on each console at slightly different moments and can desync
  the lockstep simulation (one console opens the menu / starts the mission, the other not); then both wait forever
  and the 20 s cap reports "connection lost". That is a test artefact, not a game bug.

## Co-op Input Delay option (2026-12-07, in the main build)
- `net_delay.c` + `hooks_delay.txt` (10 entries) + `game_syms_delay.txt` + `net_delay.py` (2 words), all in build_bh.sh.
- Title Options menu: "Co-op Input Delay: On/Off" (Music, Co-op Input Delay, Accept). Stored in spare option byte
  0x36e88d (+9 of the 13-byte saved block; edit copy 0x36ef51). Old saves = Off. A title-screen choice is re-applied
  after a save load (0xc6fc4 memstick load, 0x10dea8 co-op block sync) and in the lobby, so the next save keeps it.
- On: D = 2 frames (both players' inputs, host frame time and pause flags from frame N-2), lobby group "STARWDL2";
  Off: D = 0 (stock timing), lobby "STARWARS". Mismatched players never see each other's games.
- Tests: Off = 40 fps, deterministic, disconnect 20 s (regression ok). On = ~60 fps no delay, 38 at 70 ms RTT,
  24 at 200 ms + 1% loss (vs 21 / 9.5 off); positions identical on both consoles; BH mission 2 to time-out on both.
- Release EBOOT sha256 dad7317d5adcbefcd68b339341550a738d288990df79dc0cb96e5a40d143507a (in output\; previous package
  EBOOT in output_backup_2026-12-07_before_inputdelay\). Variant/test builds: build_variant.sh (DELAY=, LAGSIM=).

## Update: 4-way option + crowd sync (2026-12-07)
- Option byte 0x36e88d: 0 Off, 1 = 2 frames, 2 = 3 frames, 3 = 4 frames (cycles on Select); lobbies STARWARS /
  STARWDL2 / STARWDL3 / STARWDL4. NET_INPUT_DELAY is no longer used (DELAY= in build_variant.sh has no effect).
- bh_src/bh_crowd.c (Cantina crowd): in co-op the pick happens on a lockstep frame from the game's rand state, the
  character loads in the background and is handed to the game COOP_PUBLISH_FRAMES (120) later on both consoles; a
  console that is not done loading waits. Tested: same ids/order on both, positions match (sampling skew only).
- Measured at 35 ms one-way +-10 ms (lagsim): 2 frames ~37 fps, 3 ~48, 4 ~58; 1% loss costs ~0-2 fps.
- Experiment (NOT in the release): net_smooth.c (SMOOTH=1): every datagram sent twice + EMA of the host dt:
  ~+1 fps at 1% loss, not worth it yet. Helper research summary: stay on PPSSPP direct P2P (relay off; port-forward
  UDP 10000+ / UPnP / ZeroTier-Tailscale), rollback not feasible, moving the send earlier in the frame could give
  ~+5 fps without delay but needs main-loop surgery.
- Release EBOOT sha256 6c465e4466c74130075286934f71c7cddbcba3b5b5c731e9400bab609b4a2b77.

## Update: smoothing in the main build (2026-12-07)
- net_smooth.c + hooks_smooth.txt in build_bh.sh; double-send + host-dt EMA run only when the Co-op Input Delay
  setting is on (net_delay_enabled()). net_smooth_enable=0 disables both (test). Counters net_frames, net_hitches
  (frames > 50 ms), net_frame_max_ms. Measured (4 frames, 35 ms one-way +-10): 1% loss 24-25 -> 13-16 freezes per
  ~6300 frames, 0.5% loss 19-31 -> 12-17. Crowd co-op publish delay raised to 300 frames (removed ~1.3 s spikes).
- Release EBOOT sha256 8ed68e001791475230820d8c5e4f80c36ac34b147d0f9699152ada6e684f2d7c.

## Final state (2026-12-07, play-tested and approved)
- Everything is in the main build (`sh work/bh_src/build_bh.sh`): net_fix.c, net_delay.c, net_smooth.c + hooks_net/
  hooks_delay/hooks_smooth + net_patch.py + net_delay.py. Package EBOOT sha256
  8ed68e001791475230820d8c5e4f80c36ac34b147d0f9699152ada6e684f2d7c (rebuild reproduces it).
- Test tools kept: build_variant.sh (LAGSIM=1 -> latency simulator, never ship), setlag.py, coop_full_test.py,
  crowd_sync_test.py, opt_test.py, run_*.sh; old logs in logs\. build_merged_test.sh / build_lagsim.sh removed
  (superseded); temporary work\inject\out_* variant folders removed (rebuildable).

## Co-op input stream and Auto input delay (2026-12-14, LSW1 build only)
Built by `work/lsw1_levels/build_lsw1.sh` (`-DNET_STREAM`); `work/bh_src/build_bh.sh` keeps the old behaviour.

**Input stream** (`net_stream.c`, `hooks_stream.txt`, `game_syms_stream.txt`, `net_stream.py`):
- The frame packet (0xd8 bytes from 0x2077e4) no longer goes through the network manager's reliable channel.
  `net_stream.py` turns the manager send at 0x207914 into a nop.
- Each frame, `net_delay_tx` sends it in our own datagram on the same PDP socket and peer address (0x3acbb0).
  Every datagram repeats all frames the peer has not confirmed yet (oldest first, up to 0x1e0 bytes, the rest in further datagrams of the same moment), each one as
  the bytes that changed since the previous frame. A lost datagram is covered by the next one, one frame later;
  the 100 ms resend no longer stalls lockstep. Typical datagram: 50-190 bytes.
- A frame at its largest, every byte changed, is 219 bytes with its meta byte; with the header (28) and the measured blocks (12) that is 259.
  The limit was 0x100: such a frame was never sent and the session ended after 20 s. Now it is 0x1e0 and a `_Static_assert` holds the sum
  against it. Every build reads up to 0x200 bytes, so both limits play together. `net_size_test.py` runs the file itself on this computer.
- `wrap 0xeee08` (the manager's PdpRecv in 0xeec2c) takes our datagrams out (magic "LSN2") and hands the frames in
  order to `net_delay_push_remote`. Everything else reaches the manager unchanged; its own keepalive pings keep
  the peer timeout working.
- While the game waits for the other console, `net_sleep_watch` repeats the latest datagram every 5 ms in PPSSPP and
  every 15 ms on a PSP, so two consoles waiting on each other's lost datagram cannot deadlock.
- In PPSSPP each frame's datagram is sent a second time after the drawing (`net_stream_late`, wrap 0xf67c4), so a lost
  one is covered some ms later instead of with the next frame. That is about 120 datagrams a second instead of 60.
- Where every wait is long (`long_waits`: a slow link without a delay for it) neither happens, and nothing looks at the socket more often: all as in
  0.7.3. PPSSPP's relay is a TCP connection, where one late datagram holds up all behind it; with more of them the buttons were 1 to 2 ms slower.
- Frame numbers restart at each "RESET Network" (level load, between the two barriers). Datagrams carry the
  sender's reset count; after a reset only a newer count is taken, so packets still in flight from before it are
  never used. Everything is cleared while ad hoc is not connected.
- Both consoles still consume the same packets on the same frames: what the game simulates is unchanged.

**Waiting in PPSSPP** (`net_stream_spin`): the game waits with thread delays of 5 us. In PPSSPP each of them costs the game 0.2 ms
of its own time and the PC almost none, so the game's clock runs ahead of the real one while it waits (1.5 times as fast,
`net_wait_clock.py`), and PPSSPP then holds it back at a later picture. With the delay Off a wait of 1 ms cost a whole picture:
40 fps on a perfect link. Now the wait looks at the socket 80 times per turn, which costs the PC time and the game little, so both
clocks stay together. Waits over 16 ms get one look per turn, links where every wait is that long none: with 80 looks all the time
the game ran at 82 % speed on a link of 35 ms. On a PSP nothing of this runs (`kemulator:` devctl 3 tells them apart).

**Auto** (`auto_quick`, the default since 2026-12-26): the buttons are on average as quick as without a delay, which was the default until 0.7.3
(simulated, 24 games of 9 minutes on each of 8 links from 13 to 24 ms: 1.2 ms quicker to 0.1 ms slower). When the link gets better in the middle of
a game they can stay at 33.5 ms for a while, where none would have 27 to 31: 17 -> 15 ms 12 s in the middle and at most 100 s in 27 games, 17 -> 13 ms
at most 12 s. An improvement of only 1 ms can go unnoticed for longer (17 -> 16 ms: up to ten minutes).
- Without a delay a frame lasts until the other console's buttons are there, and then to the next picture. At about 11 to 15 ms one way
  that is always two pictures: 33 ms from the buttons to the picture, 30 fps. One frame of delay takes 33 ms too and shows both pictures.
- On faster links one frame of delay would be slower (33 instead of 25 ms), on slower ones it is late too often. The border depends on the
  jitter and the computers, so Auto measures the frame time without a delay, tries the one frame where it can pay (the round trip is at most two
  frames), measures again and goes back when the buttons are more than 1.5 ms slower, after a second already when they are 4 ms slower.
  Then not again for a minute (another link) or five (the same): no change to and fro.
- The frame of delay stays only while it is needed: it is taken back and the frame time without it measured for 3 to 5 s (30 fps, the buttons as
  before). That happens at once when the link gets 2 ms better, and after two minutes when it seems 1 ms better (on an unchanged link the measurement
  itself can say so: up to 4 times in 9 minutes). Otherwise it is due every two minutes, but in a moment in which nobody minds: a menu, a cutscene
  (`net_quiet`, lsw1_netmsg.c) or the start of a level; only when none came for ten minutes it happens in the middle of the game.
  The start of a level can shift the two consoles' pictures against each other; when the frame is then the slower one, or has to be tried anew,
  30 fps last longer (4 of 21 level starts in `coop_sim_test.py`, links of 17 to 20 ms).

**Smooth, measured arrivals** (`auto_measured`, 2026-12-23, called Auto until 2026-12-26): as much delay as 60 frames per second need.
- Each console notes for every frame how long after its start on the other console it arrived. The clocks' unknown offset is in
  that number, with opposite signs on the two consoles. Per block of 8 frames it keeps the smallest and the largest value; the
  client sends its last 3 blocks along in every datagram (12 bytes).
- The host pairs the two consoles' blocks. Half the difference of the two smallest values is the offset; what is left is how long
  the slowest frame of the block took in each direction. The last 90 pairs (12 s) are the window.
- It takes the delay with the smallest cost: 16 per frame of delay + the number of blocks a minute that would still be late. A
  delay of D frames covers a + b <= 2 D frame times (the two directions together: the consoles' starts settle in between).
  In PPSSPP 12 ms more are allowed, for the odd late packet only: the delay must cover the usual (median) times without them.
- More delay at once when the window says so or when two pairs in a row need it; less after 2 s in which less would have done:
  when a link gets better at once, up to about 14 s later, when the window has forgotten the worse one.
  Range 0-12 frames in PPSSPP (0 only when the times are within about 6 ms), 1-12 on a PSP.
- A packet that comes while the receiving console itself stood still says nothing about the link and is not counted.
- A new level starts with the delay the last one ended with. Before, every level started again at 3 frames.
- The frame time without the waits is measured and sent too, so the delay fits games that run below 60 fps.
- The decision travels and is applied as described below.

**Smooth from the waits** (`auto_decide`, the first version; used only until the other console's measurements arrive):
- Starts at 3 frames. Each console counts, per half second (30 frames, or 500 ms when the frame rate is down), the
  frames whose remote packet was not there yet (stalls), how long they waited on average (each wait counted up to
  100 ms), and the fewest packets queued ahead (depth). The client sends its numbers in every datagram.
- The host decides for both:
  - more delay when BOTH consoles stalled at least twice in the window (one console alone stalling is lockstep
    pacing, or the other console pausing once): at once by the shortfall of the console that waited less, its
    average wait in 60 Hz frames rounded up (at least one frame);
  - less delay after 5 s in which one console never stalled and the two depths add up to 4 or more: by the
    surplus over one spare packet each, (depth sum - 2) / 2 frames at once;
  - a step up within 10 s of a step down doubles the time needed for the next step down (up to 20 s; back to 5 s
    30 s after the last step down). Range 1-12 frames (12 frames = 200 ms, for links up to about 150 ms one way).
- The decision travels in a meta byte of one of the host's frame packets (k = k frames more, 0x80 | k = k fewer).
  Both consoles consume that packet on the same frame and apply the change from the next frame on, to both players'
  packets: +k plays the previous packets k more times, -k drops one extra packet of each player on each of the next
  k frames. Both consoles keep consuming identical packets.

**Option and lobbies:** "Co-op Input Delay" is Auto, Smooth or Off. Option byte 0x36e88d: 0 Auto (also every save whose player never chose),
1 Smooth (also a save whose player chose the old Auto), 0x80 Off. The host's setting counts for both players: its save block goes to the client
at a join with this byte in it, and `net_opt_transfer` (called by lsw1_coop.c) keeps it on both consoles for the session and gives the client
its own byte back. The pause menu's Options can change the byte in the middle of the game, on either console: that counts from the next join on,
and the menu says "(next game)" behind it. Two consoles that start a level with different delays wait for ever or drift apart.
Before, each setting had its own ad-hoc group, and two players with different settings never saw each other.

There is one ad-hoc group per version of the game: `STARWxyz`, which the LSW1 hook (lsw1_coop.c) makes `L1ARWxyz` and the HD build `L1ARHxyz`. xyz comes from
the sources (`coop_id.py`, put in by build_lsw1.sh; what it leaves out and why is in it). Both consoles simulate everything from the same buttons, so two versions that differ in
what the game does drift apart without a word: 0.7.3 and 0.7.4 in one lobby had another random state in the Diner after 4 s. A player of another
version in the lobby is found by an ad hoc scan (net_fix.c `ctl_scan`, PPSSPP only) and the lobby says so (lsw1_netmsg.c). Until 2026-12-26 the groups were
STARWNT0 (Off) and STARWNTA (Auto).

**Tests:**
- `net_stream_test.py SYMS OPT LABEL`: two clients, connect, drop in, both players walk for 20 s per network
  profile. Reports frames per second, the counters, and whether both consoles agree on both characters' positions.
  Needs the test-only lag simulator build: `NET_LAGSIM=1 LSW1_OUT=work/inject/out_lsw1_lag sh work/lsw1_levels/build_lsw1.sh`.
- The game counts its own frame pacing for the test (`ns_stat` in net_stream.c): gaps over 25 / 50 ms between co-op
  frames, the longest gap, and the lowest frame rate over any second. `net_stream_test.py` reports them for the first
  6 s after each link change (Auto adapting) and for the 14 s after (steady play).
- Measured on PPSSPP 1.20.4 (two emulators on one PC): single player has no gap over 18 ms in 60 s. In co-op both
  emulators' ad hoc delivery pauses about 190 ms one or two times per 15 s. **Those pauses were the test's own**
  (found 2026-12-23): the test emulators run without sound, and without sound PPSSPP does not pace the time in which a game shows no
  picture (`DoFrameIdleTiming`), so one emulator runs ahead. With sound on (volume 0) they are gone. Measure co-op
  only with sound on, as `net_bench.py` does.
- `opt_auto_test.py`: the Options menu item goes through Auto, Smooth, Off, and Accept stores the choice.
- `coop_feel.py` with `coop_link.py`: lag, frame rate, stutter and processor time on slow links and slow computers, for any version (macOS and Windows).
- `net_size_test.py`: datagrams at their largest, without an emulator. `coop_sim_test.py`: two consoles made of net_delay.c and net_stream.c
  themselves over a simulated link: every pair of settings, a setting changed in the pause menu, Auto on links that change, a forged delay. `net_leave_test.py`: the ways out of
  the network and a join that fails, from net_fix.c and lsw1_netmsg.c. `coop_id.py --check`: nothing that decides the game is missing in the version's name. `adhoc_proxy.py`: a slow or lost ad hoc server, for `check_netgone.py`.
- `net_bench.py GAME_DIR LABEL [OUT.json]`: two clients through `net_relay.py`, a relay on this PC that delays, drops and bunches the
  datagrams, for eight kinds of link. Per link: fps, game speed, late pictures per minute, the time from a player's buttons to the
  picture that plays them, all on the PC's clock, and whether the two games are the same on every frame. Needs a build with
  `NET_TRACE=1` (test only). `LEVEL=far` also changes the level. `net_relay.py` alone tests itself.
