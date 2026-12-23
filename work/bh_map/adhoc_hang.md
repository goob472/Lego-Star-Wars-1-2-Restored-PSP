# LEGO Star Wars II (PSP, ULUS10155) - Wireless Lobby / Create Game hang on "Accessing network..."

> **Correction (2026-12-23, #209):** the text ids are known now (table 0x36ef68). State 0 shows 1508 "Connecting to network...";
> 1512 "Accessing network..." is state 1, the **host waiting for a player to join**, so it is no sign of a hang. The table is in
> `LSW1-PSP/PORT_NOTES.md`, "The Wireless Lobby's messages".

Static analysis only (no emulator was run). Tags: **[F]** = fact read from the decompile/asm/PPSSPP source, **[H]** = hypothesis/guess.
Addresses are Ghidra/PSP vaddrs of BOOT.BIN (file offset = vaddr + 0x74). Sources: `work/dump_psp/<entry>.c`, `work/asm_psp/<entry>.asm`, `work/inject/in/BOOT.BIN` (stub/NID tables), PPSSPP v1.20.4 sources (raw.githubusercontent.com/hrydgard/ppsspp/v1.20.4/Core/HLE/{sceNetAdhoc.cpp,proAdhoc.cpp,sceNet.cpp,NetAdhocCommon.h}, Core/Config.cpp).

## 0. Short answer

* **[F]** The game does NOT use sceNetAdhocMatching and NOT sceUtilityNetconf. It uses raw `sceNetAdhocctl` (Init / AddHandler / **Connect("STARWARS")** / GetState / GetParameter / Disconnect) plus `sceNetAdhocPdp*` for lobby traffic. (`Scan`, `Join`, `Create` are imported but never called.)
* **[F]** The "Accessing network..." screen is the Wireless Lobby screen drawn while the lobby state machine is still in state 0 (`FUN_0010dfc0`, state value `DAT_003ace18`). It leaves state 0 only after the game has seen **(a) the ADHOCCTL handler callback with event 1 (CONNECT) AND (b) `sceNetAdhocctlGetState()==1`** and after that `FUN_000ee068` runs. There is **no timeout** in that wait (`check_connect_completed`, 0x00054c0c). The only escape is Connect() returning an error 5 times (then error screen "Connect to network failed").
* **[F]** Therefore the hang = PPSSPP accepted `sceNetAdhocctlConnect` (returned 0, thread resumes) but the CONNECT event/state never arrived (or arrived with an ERROR event loop). In PPSSPP 1.20.4 the CONNECT event is generated **only** when the ad-hoc server sends `OPCODE_CONNECT_BSSID` back over the metasocket (proAdhoc.cpp ~l.1485-1523). So the root cause is almost certainly on the server/handshake side, not in the game logic.
* **[H]** Most probable concrete causes, ranked in section 4. The one cheap live test (section 6) separates them in about 1 minute.

## 1. Text IDs and the functions that show the screen

english.txt (PSP block, ids 1500+): 1506 "Create Game", 1507 "WLAN switch is off", 1508 "Connecting to network...", 1509 "Connection to network lost", 1510 "Connecting to host...", 1511 "Connection to host lost", **1512 "Accessing network..."**, 1513 "Communicating with network...", 1514 "Disconnecting from network...", 1515 "You have been rejected from the host", 1516 "Power has been suspended", 1517 "Connect to network failed", 1518 "Connection Error: WLAN switch is off. Please turn WLAN switch on.", 1522 "Wireless Lobby", 1524 "Join Game", 1528 "Connection to other player lost."

* **[F]** The text ids are never loaded as immediates anywhere in BOOT.BIN (no `li 0x5e8` etc.); the 14 lobby strings are fetched into pointer variables `DAT_003706f0..00370748` by a path I could not locate statically. So the **exact id-to-state mapping is [H]**. What is [F] is the structure of the drawing code:
  * `FUN_0010dfc0` (lobby draw), switch on `uGpffffaeac = FUN_00209084() = DAT_003ace18` (= lobby object 0x003acdf8 + 0x20, "current lobby state"):
    * state 0 -> `DAT_003706f8` (default branch; I assume this is 1512 "Accessing network..." [H]); state 1 (hosting) -> `DAT_00370708`; state 2 (lobby list with entries from `FUN_00208f74/84`, "Create Game" is entry 0) -> list; states 3/4 -> `DAT_0037070c`; state 5 (error) -> by error code `FUN_002090c4()` (= +0x54): 1 -> `DAT_00370720` (WLAN off), 2 -> `DAT_0037071c` (connect failed), 3 -> `DAT_00370748`, 4 -> `DAT_00370714`, 5 -> `DAT_003706fc` (power).
  * `FUN_0010dca0` (lobby input/update, called from the frontend): calls `FUN_00208e88` (init lobby object, once) then `FUN_00208eb8` (per-frame net update) each frame; state 2 + "Create Game" (menu index 0, `*(param_1+0x34)==0`) -> `FUN_00209074(1)` = set target lobby state 1 (HOST); other entries -> `FUN_00208fc0(n-1)` join.
  * Lobby object `DAT_003acdf8` (base): +0x04 inited, +0x20 cur lobby state, +0x24 target lobby state (0 idle,1 host,2 browse,3 client,4 in game,5 error), +0x28 cur net, +0x2c target net (1 = lobby net "STARWARS", 3 = joined game net name at +0x8c), +0x30 connect retry counter, +0x54 error code, +0x68 cached netstate, +0x6c lobby group name "STARWARS".

## 2. State machine and the sce* calls, in order  [F]

Per frame `FUN_00208eb8 -> FUN_00207554(lobby)` (0x00207554):

1. `FUN_000550a0` dispatches on the game's own net state `uGpffff8938` (set by `change_state` 0x000549e8): 0 idle, 1 scanning (dead, Scan is never called), **2 connecting**, 3 connected, 4 disconnecting. It runs `check_connect_completed` (0x00054c0c) when state==2, `check_disconnect_completed` (0x00054cfc) for 4, `check_errors` (0x00054ff0) for 0/3.
2. `FUN_00206e5c` (0x00206e5c) lobby-state transition; for target 1/2/3 it first requires `FUN_000ede88` (net layer ready, +0x188) and that cur net (+0x28) == target net (+0x2c). It first sets target net = 1, so nothing else happens until the lobby net is connected; only then `cur lobby state := target` ("Now setting HOST in Lobby Network" for target 1) and `FUN_000ee068` (resume: PdpCreate), `FUN_000ee1e4`, `FUN_000ee8c0`.
3. `FUN_00207164` (0x00207164) network connect FSM with netstate: if cur net==0 and netstate==0 -> `FUN_00055138(lobby+0x6c)` = **sceNetAdhocctlConnect("STARWARS")** (then `change_state(2)` = takes the "network critical section" semaphore) and retry counter +0x30++ (count 1..4 logs "Connect to network failed retrying...", at >=5 -> `FUN_00207120(...,2)` = error code 2, state 5, "Connect to network failed"). If netstate==3: "Connected to network", `sceNetAdhocctlGetParameter` (copies group + BSSID/MAC), sets cur net = target net. Leaving: netstate 3 + different target -> `sceNetAdhocctlDisconnect`; netstate 0 -> "Disconnect complete".
4. `FUN_00207554` tail: if +8==0 calls `sceWlanGetSwitchState` (NID 0xD7763699, stub 0x2183d8); 0 -> error code 1 "The WLAN switch is switched OFF". JOIN TIMED-OUT counter (error 4) only applies to joining.

One-time init (`FUN_002069b8`, 0x002069b8 -> `FUN_00054ed0`):
`sceUtilityLoadNetModule(COMMON=1)`, `(ADHOC=2)` at boot (`FUN_00043648`, only if its 4th arg != 0) -> `sceNetInit(0x20000,0x20,0x1000,0x20,0x1000)` -> `sceNetAdhocInit()` -> `sceNetAdhocctlInit(0x2000, 0x30, &adhocid)` where adhocid = {type 0, "ULUS10155"} (US) or "ULES00479" (EU) (`DAT_0025ce00`, copy by `FUN_00054de0` to 0x241dd4; default "ULUX80209") -> reset flags -> **`sceNetAdhocctlAddHandler(FUN_000548c4, 0)`** -> `sceNetEtherStrton("00:00:00:00:00:00")`, `sceUtilityGetSystemParamString(1=nickname)`, `scePowerRegisterCallback`. Shutdown (`FUN_00054e0c`): DelHandler, `sceNetAdhocctlTerm`, `sceNetAdhocTerm`, `sceNetTerm`.

Handler `FUN_000548c4(event,error)` (0x000548c4) only sets bits in `DAT_0025b194`: event0 ERROR -> bit0 + error code in `DAT_0025b198`; **event1 CONNECT -> bit1 (0x2)**; 2 DISCONNECT -> 0x4; 3 SCAN -> 0x8; 4 -> 0x10. The flags are **never cleared** except bit0 (`FUN_000549ac`) and at init (a stale CONNECT bit survives).

`check_connect_completed` (0x00054c0c): `if(!(flags&1) && !(flags&2)) return 0 /*keep waiting, silent*/;` then error code check (<0 -> change_state(0) -> Connect retried next frame) then `sceNetAdhocctlGetState`; `==1` -> `change_state(3)`; else logs "bad state" and just tries again next frame.

NID -> import table (BOOT.BIN `.lib.stub`, parsed from `.rodata.sceNid`):

| stub | NID | function |
|---|---|---|
| 0x2183d8 | D7763699 | sceWlanGetSwitchState |
| 0x2183e8 | 0AD043ED | sceNetAdhocctlConnect |
| 0x2183f0 / 0x218408 | 20B317A0 / 6402490B | AddHandler / DelHandler |
| 0x2183f8 | 34401D65 | sceNetAdhocctlDisconnect |
| 0x218410 / 0x218418 | 75ECD386 / 81AEE1BE | GetState / GetScanInfo |
| 0x218420 / 0x218428 / 0x218430 | 9D689E13 / DED9D28E / E26F226E | Term / GetParameter / Init |
| 0x2183e0, 0x218400, 0x218438 | 08FFF7A0, 5E7F79C9, EC0635C1 | Scan, Join, Create (imported, **never called**) |
| 0x218450/60/88/90 | 6F92741B / 7F27BB5E / ABED3790 / DFE53E03 | PdpCreate / PdpDelete / PdpSend / PdpRecv |
| 0x218440, 0x2184a0, 0x218480 | 157E6225, E1D621D7, A62C6F57 | PtpClose, AdhocInit, AdhocTerm |
| 0x2184c0 / 0x2184b0 / 0x2184c8 / 0x2184d0 | 39AF39A6 / 0BF0A3AE / 89360950 / D27961C9 | sceNetInit / GetLocalEtherAddr / EtherNtostr / EtherStrton |
| 0x2184d8 / 0x2184e0 | 1579A159 / 34B78343 | sceUtilityLoadNetModule / GetSystemParamString |
| 0x218518 | 04B7766E | scePowerRegisterCallback |

Lobby traffic after connection (not yet involved in the hang): `FUN_000553d4` PdpCreate(local MAC, port, 0x5a4), `FUN_0005561c` PdpSend, `FUN_00055570` PdpRecv, broadcast MAC ff:ff:ff:ff:ff:ff (`FUN_0005525c(3)`). The host advertises by PDP broadcast; joiners build the list from received packets (`FUN_00207310`, 0x58-byte entries).

## 3. How PPSSPP 1.20.4 emulates exactly these calls

* **sceNetAdhocctlInit** (sceNetAdhoc.cpp ~l.1993): stores product code, creates the fake "AdhocThread" (prio/stack from the game: 0x30 / 0x2000; it runs `__NetTriggerCallbacks`), starts the `friendFinder` thread, and, if `EnableWlan` and not yet logged in to the server, **blocks the game thread (WAITTYPE_NET) until login or up to `adhocDefaultTimeout` = 5 s** (NetAdhocCommon.h). On timeout it still returns 0 (LOGIN op is not turned into an error).
* **friendFinder thread** (proAdhoc.cpp ~l.1362+): DNS-resolves `proAdhocServer` once at thread start (OSD "DNS Error Resolving ..."), then `initNetwork` (connect to `server:27312`, 5 s timeout, OSD "Failed to connect to Adhoc Server"; sends OPCODE_LOGIN with the 9-char game id). Skips connecting if the server IP equals this instance's own 127.0.0.<id> and `EnableAdhocServer` is false. A login attempt is retried **only on demand** (`isAdhocctlNeedLogin`, set by Init and by every Connect).
* **sceNetAdhocctlConnect** -> `NetAdhocctl_Create` (l.3606): `EnableWlan=false` -> returns -1; name must pass `validNetworkName` ("STARWARS" is fine); if state is already CONNECTED/GAMEMODE it returns **0 and posts an ERROR event (ALREADY_CONNECTED)**; if `DISCONNECTED && !isAdhocctlBusy` it sets `adhocConnectionType=ADHOC_CONNECT`, `isAdhocctlNeedLogin=true`, blocks the caller in `WaitBlockingAdhocctlSocket` until the OPCODE_CONNECT packet is sent. If the server socket is not writable/connected this retries every 0.5 ms for 5 s, then **returns SCE_NET_ADHOCCTL_ERROR_BUSY** (game then retries; 5 tries x ~5 s +  Init 5 s = about 30 s of a frozen game thread before the error screen); returns BUSY immediately if `isAdhocctlBusy` or a request is pending.
* **Event delivery**: only when the server answers `OPCODE_CONNECT_BSSID` does friendFinder call `notifyAdhocctlHandlers(ADHOCCTL_EVENT_CONNECT,0)`. `__NetTriggerCallbacks` (AdhocThread) then (1) enqueues the game handler as a mips call (event 1), (2) schedules the **state change to CONNECTED after `adhocEventDelay/2` = 1.0 s for ADHOC_CONNECT** (2.0 s for Create) (`ScheduleAdhocctlState`). So the game legitimately sees the CONNECT bit about 1 s before `GetState` returns 1; `check_connect_completed` just logs "bad state" and re-polls each frame - this is NOT a hang source. `sceNetAdhocctlGetState` is a plain read of `adhocctlState`.
* **sceNetAdhocctlGetParameter** returns the cached `parameter` (group, BSSID from the server packet, nickname) once Init was done.
* **sceWlanGetSwitchState / DevIsPowerOn** return `g_Config.bEnableWlan` (so 1 with EnableWlan=True). **EnableWlan default is False and the setting is PER_GAME** (Config.cpp l.1052): a `PSP/SYSTEM/ULUS10155_ppsspp.ini` could override the global one - none exists in `PPSSPP/memstick/PSP/SYSTEM` today.
* **Config knobs vs this game**: `ForcedFirstConnect` only matters for PTP connect/accept (sceNetAdhoc.cpp l.4438, 4795) - this game uses PDP -> **irrelevant**. `MinTimeout` only raises PDP/PTP/poll socket timeouts -> irrelevant for the Connect stage. `EnableUPnP` only adds port mappings for PDP/PTP sockets (l.2222, 4200...) -> irrelevant for the Connect stage (can only slow/jitter later; turn off for LAN). `PortOffset` shifts PDP/PTP ports (+10000) - must be equal on both sides; server port 27312 is fixed. `WlanAdhocChannel` only fills `parameter.channel`; the game never scans -> irrelevant. GameMode: not used.
* **Relay mode**: `AdhocServerRelayMode=0` (Auto) + `proAdhocServer=socom.cc` -> metadata.ppsspp.org/adhoc-servers.json lists socom.cc with `data_mode: AemuPostoffice`, so the instance runs in **"Relay server mode"** (OSD shown by sceNetAdhocInit). All PDP traffic then goes through the postoffice client (`pdp_create_postoffice`; `ERROR_NET_NO_SPACE` if relay is disabled after failures). This does not affect the Connect/CONNECT-event stage but affects lobby discovery afterwards (see 4 / H5). The local built-in server (EnableAdhocServer=True) is only used if `proAdhocServer` is localhost/127.x; with socom.cc it merely binds 27312 uselessly (second instance cannot bind).
* **Harness note [F]**: `work/harness/PPSSPP/memstick/PSP/SYSTEM/ppsspp.ini` already has EnableWlan=True, EnableAdhocServer=True, proAdhocServer=localhost. p1.ini / p2.ini only override MacAddress/NickName (+p2: EnableAdhocServer=False) - good, P1 hosts the server. If the harness is run with p1.ini/p2.ini as *replacements* for the ini instead of overlays, EnableWlan would be False (default) and the game would show the WLAN-off error instead.

### Known issues / references
* LEGO Indiana Jones 2 (same Traveller's Tales net code family): https://github.com/hrydgard/ppsspp/issues/13289 - connection error pop-up after selecting a peer; maintainer analysis: game sends one UDP datagram and shows an error if no reply (datagram lost or receiver not bound yet); PDP-recv polling interval differences; still open. Related timing PR: https://github.com/hrydgard/ppsspp/pull/13519 (reworked Adhocctl/Apctl state timing; claimed to help #13289).
* Regression warning: https://github.com/hrydgard/ppsspp/issues/23204 - dev builds after 1.20.4 broke online ad hoc for some games; 1.20.4 is reported as the last good version (so do not upgrade to testing builds while diagnosing).
* How-to: https://github.com/hrydgard/ppsspp/wiki/How-to-play-multiplayer-games-with-PPSSPP (server IP, built-in server, disable UPnP for LAN/localhost, port forwarding). Forum thread: https://forums.ppsspp.org/showthread.php?tid=29122 (generic).
* I found **no** report specific to LEGO Star Wars II lobby on PPSSPP (compat list only lists ULUS10155 as playable: https://forums.ppsspp.org/showthread.php?tid=1473). Everything below for this exact game is inference.

## 4. Root cause ranking (what makes the game wait forever on 1512)

Common precondition [F]: game thread passed `sceNetAdhocctlConnect` without error (otherwise the counter would reach 5 and show "Connect to network failed"), i.e. Connect returned 0 and no valid CONNECT+state==1 followed.

1. **[H, most likely] OPCODE_CONNECT_BSSID never comes back from the server** after the LOGIN/CONNECT was accepted, e.g. server at socom.cc reachable but not answering this game id/group in this mode, session dropped silently, or the packet is lost because the connection was established late (friendFinder logs in only on demand). Note: even with a "working" server the OSD would show "Failed to connect to Adhoc Server" only on connect errors, not for silence.
2. **[H] Blocking-then-BUSY path misread as hang**: if the server is unreachable/slow, Init (5 s) + 5 x Connect (5 s each, thread frozen) ~ 30 s of completely frozen picture before the error screen. A tester that waits <30 s sees an eternal "Accessing network...".
3. **[H] Stale PPSSPP state**: Adhocctl already CONNECTED (previous visit to the lobby, savestate, or `sceNetAdhocctlTerm` not completing) -> Connect returns 0 and posts only an ERROR(ALREADY_CONNECTED) event; game does change_state(0), retries 5 times (each returns 0 + error event), then error 2. Restart PPSSPP between attempts to rule out.
4. **[H] Event thread starvation**: handler callbacks are run on PPSSPP's AdhocThread (prio 0x30 given by game). If the game main thread never yields with a higher priority, callbacks do not run. The game's loops use `sceKernelDelayThread` (stub 0x2187e8; e.g. 5-500 us) so this is unlikely, but cannot be excluded statically.
5. **[H] Relay mode specific**: with Relay (socom.cc) the lobby PDP broadcast (host advert) and PdpCreate go through the postoffice; if the relay is flaky `pdp_create_postoffice` fails -> later "Create Game" state shows nothing/hangs in state 1. This hits **after** the lobby connects, so only relevant if the owner's "accessing network" screen is actually the host-creation phase (state 1 draws a different text pointer, `DAT_00370708`, which I could not map to a text id).
6. Not causes (ruled out by code): UPnP, MinTimeout, ForcedFirstConnect, Wlan channel, GameMode, sceUtilityNetconf, AdhocMatching (none used), the 1 s CONNECT-state delay (game re-polls), the critical-section semaphore (created count 1; Exit thread is the only other user).

## 5. Ranked fixes

### A. Config (no game change)
One PC, two instances (use the harness): 
1. P1: `EnableWlan=True`, `EnableAdhocServer=True`, `proAdhocServer=localhost` (or 127.0.0.1); P2: `EnableWlan=True`, `EnableAdhocServer=False`, `proAdhocServer=localhost` (P2 must NOT run its own server; P1 must keep the server enabled or it will refuse to connect to itself - proAdhoc.cpp l.2235).  
2. `EnableUPnP=False`, `AdhocServerRelayMode` = off/P2P (not Auto; for localhost Auto already resolves to P2P because localhost is not in the relay list), `PortOffset=10000` on both, different `MacAddress`/`NickName` on both (harness already does), both instances the same disc/region (adhoc id "ULUS10155" vs "ULES00479").  
3. Start P1 first, wait for the OSD "Ad Hoc multiplayer: P2P mode"; then enter Wireless Lobby on P1, wait **>=35 s** before concluding; then P2.  
4. Do not enable per-game overrides; do not use dev builds newer than 1.20.4 (#23204).

Online with a friend:
1. Easiest: both on the **same public server**, e.g. `proAdhocServer=psp.mgn.pub` or `socom.cc` (relay mode, no port forwarding) - but confirm via the server's status page it is up; if relay misbehaves try a P2P server or a custom one with `AdhocServerRelayMode` off.  
2. Or host-run server: host `EnableAdhocServer=True`, `proAdhocServer=localhost`; friend `proAdhocServer=<host public IP>`; forward TCP 27312 and UDP/TCP 10000-10100 (PortOffset range) to the host, UPnP only if the router supports it; friend `EnableAdhocServer=False`.  
3. Same PPSSPP version (1.20.4) and same PortOffset on both sides; restart PPSSPP after any failed attempt (stale state, cause 3).

### B. Game patches (BOOT.BIN; apply only to a copy in work/inject; untested [H])
* **P1 - make the connect check independent of the event** (cures causes where the CONNECT callback is lost or arrives in a way the game mis-handles but `GetState` becomes 1): at `0x00054c2c` replace `beq a0,zero,0x00054cc4` (bytes `25 00 80 10`, file offset 0x54CA0) with `nop` (`00 00 00 00`). `check_connect_completed` then always proceeds to the error check + `sceNetAdhocctlGetState`, and advances to netstate 3 as soon as PPSSPP reports state 1. Does **not** help if the server never answers (state stays 0).
* **P2 - diagnostic only**: raise the retry limit so a slow server does not show the error screen: at `0x0020721c` `slti a0,a0,5` (`05 00 84 28`, file offset 0x207290) change immediate to 0x7FFF (`ff 7f 84 28`). Not a fix.
* No "overly strict" check or logic bug found in the connect path itself: the missing timeout and the never-cleared CONNECT flag (`DAT_0025b194`, bit 2) are design weaknesses, not the cause on their own.

## 6. One short live test that confirms/denies (when testing is allowed)

Single instance with the owner's config, Settings -> Tools -> Developer tools -> Logging: set **sceNet = Debug** (or run with `--log` equivalent), go START -> Wireless Lobby, wait 40 s, then read the log:
* "sceNetAdhocctlConnect(STARWARS)" absent + Init lines only -> game never reached Connect (FSM stuck earlier; look for WLAN/other).
* "Failed to connect to Adhoc Server" / "DNS Error Resolving" OSD, or Connect lines followed by `SCE_NET_ADHOCCTL_ERROR_BUSY`/"Socket is busy" -> cause 2/1 (server unreachable); fix with section 5A localhost test.
* Connect logged, "Incoming OPCODE_CONNECT_BSSID" **absent** -> cause 1 (server silent/relay).
* "Incoming OPCODE_CONNECT_BSSID" and "AdhocctlCallback: [EVENT=1]" present but lobby still stuck -> cause is in game (apply P1 / look at PdpCreate + state 1/2 path).
* "AdhocctlCallback: [EVENT=0][Error=...ALREADY_CONNECTED]" -> cause 3 (stale state).
Expected PASS signature: Connect -> BSSID -> EVENT=1 -> ~1.0 s later GetState returns 1 -> `sceNetAdhocctlGetParameter` -> `sceNetAdhocPdpCreate`.

---

# ADDENDUM 2 - after connect: "Communicating with network", brief lobby, then "Connection to other player lost"

New owner observation (single PPSSPP instance, Create Game, AdhocServerRelayMode=0 (Auto), proAdhocServer=socom.cc, built-in server on or off): "Accessing network" takes 1-2 min, then "Communicating with network", lobby visible for ~1 s, then "Connection to other player lost" and the characters go black. So the Adhocctl CONNECT eventually succeeded (this resolves cause 1/2 of section 4 in favour of a *slow/flaky* server path, not a dead one). Still static only.

## A. Which code produces "Connection to other player lost"  [F unless marked]

* Text 1528 "Connection to other player lost." is the **error screen for lobby error code 3**. Evidence: the error code switch in `FUN_0010dfc0` (state 5) maps code 3 to `DAT_00370748`, the highest-addressed of the 14 lobby text pointers; id 1528 is the last/newest PSP string (appended after 1527 with a different separator in english.txt). The id->pointer link itself is [H] (ids are never immediates), but the code-3 setter below is [F] and its semantic ("other player" lost) matches 1528 exactly.
* Only one writer sets code 3: **`FUN_00208bcc` (0x00208bcc), the "Peer Left" callback** of the game's own network layer listener (vtable 0x0025a408: +0x0c OnMessage 0x208490, +0x14 PeerRequest 0x208944, +0x1c PeerJoined 0x2089c0, +0x24 **PeerLeft 0x208bcc**, +0x2c PeerDead 0x208cd4 which only logs "Peer Dead!"). Condition (asm 0x00208bf4-0x00208c4c):
  `PeerLeft(addr)`: `addr == DAT_003acbb0/6 ("other machine" MAC+port)` **and** `(lobby+0x38 != 0 || lobby+0x3c != 0)` -> `FUN_00207120(lobby,..,3)` = lobby state 5, code 3. Second test at 0x208c58: same address and `DAT_0025d1a4 != 0` -> code 4.
* `lobby+0x38` is set to 1 only when the lobby enters **state 4** (`FUN_00206e5c`, target 4) or via network message 9 in state 2/net 2; `+0x3c` is set by message 7 (start) or after 6 resends. `DAT_003acbb0` starts as 00:00:00:00:00:00 and is only overwritten by PeerRequest (0x208944) / PeerJoined (0x2089c0) with a **non-self** peer address (self is explicitly ignored in 0x2089c0).
* **=> For this error to appear, the game must already have (a) a remote peer connection and (b) progressed to the "start game" state.** Entering state 4 from the hosting state needs an incoming network **message type 9** (`FUN_00208490` case 9: hosting/client state on lobby net -> `+0x24=3, +0x2c=2`, later 4). A lone host that is truly alone can never receive type 9 and never gets PeerLeft for a real peer. Therefore **some other node talked to the host** (see C). [F: logic; H: that this is what happened].
* PeerLeft is raised by `FUN_000ee8e4`/`FUN_000f22d8` when a connection is flagged closing (`conn+0x10`) with nothing queued, and for *all* connections by `FUN_000edf28` (network shutdown, called from `FUN_000edffc` <- lobby "Processing SHUTDOWN" `FUN_00206c14`). PeerDead (silence) never produces an error screen.

## B. What the game does on the wire after CONNECT  [F]

* Socket: `FUN_000ee068` -> `sceNetAdhocPdpCreate(localMAC, port 0x400 (=1024), bufsize 0x5a4, 0)` (`FUN_000553d4`). PPSSPP port = 1024 + PortOffset (10000) = **11024**. Local MAC from `sceNetGetLocalEtherAddr`.
* Own reliable-UDP layer on that one PDP socket ("NetBuffer/NetSession", 0xe40-byte connection slots, up to 8). Per-frame pump `FUN_000ef470`: `FUN_000eec2c` PdpRecv loop (**buffer 0xff = 255 bytes per datagram**, `FUN_00055570`), `FUN_000eefe4` resend, `FUN_000ef2f0` per-connection timers, `FUN_000ef3c8` expiry of discovered hosts.
* **Time base**: `FUN_000f25d0` = ms (sec*1000+usec/1000) from `sceKernelLibcGettimeofday`.
* **Host advertisement**: type-0 message (0xd8 bytes) to broadcast `ff:ff:ff:ff:ff:ff:0x400` (`FUN_000ef730/000ef6d0`); listeners store it in a 3-slot ring (`FUN_00208490` case 0). Discovered hosts expire after **10000 ms** without refresh (`FUN_000ef3c8`, constant 10000).
* **Keep-alive**: per connection `FUN_000f0fd4`/`FUN_000f0ea4` sends a HELLO (type 2) when `(30000 - (now-lastRecv))/2 < now-lastHello` or `now-lastHello > conn+0xe30`; reply type 3 carries the RTT (`FUN_000f1b14`, smoothed 0.8/0.2). Resend of reliable packets every 0x23 = 35 ms, up to 100 tries.
* **Dead time-out**: `DAT_0025bf48 = 30000 ms` (set at `0x00206b74` `li a0,0x7530` in `FUN_002069b8`); `DAT_0025bf44==1` would disable it. Expired connection => PeerDead callback => **log only**. So a slow/jittery network by itself does NOT trigger error 3 in this build; it needs the PeerLeft path (closing flag or shutdown).
* Lobby messages use the zero MAC (`DAT_003acbb0`) as "no peer yet": sending to a non-member is dropped by the game ("thou shall not send messages to non-members", `FUN_000ef4e0`), so a lone host sends only the broadcast adverts.

## C. Why PPSSPP 1.20.4 can feed the host a peer / PeerLeft when "alone"  [F = source, H = inference]

1. **[F]** PDP broadcast in PPSSPP is not a LAN broadcast: `sceNetAdhocPdpSend` to ff:ff:ff:ff:ff:ff (sceNetAdhoc.cpp ~l.2424-2490) loops over **every peer the ad-hoc server lists in your group** (`friends`, skipping `last_recv==0`) and sends to each. Self is not in the list. With the group name hard-coded by the game as **"STARWARS" (0x0023979c)** and game id ULUS10155, on the public server you share one group with every other LEGO Star Wars II player who is currently in the Wireless Lobby, plus any **ghost/stale sessions** (your own earlier PPSSPP run, crashed instances, other test accounts). Their adverts reach you and yours reach them.
2. **[H, most likely]** A stranger/ghost peer on socom.cc (or the owner's own second device/harness instance) answered the host's advert with a connection request/type-9 message; the host moved to state 3/4 ("characters turn black" = in-game/transition render with no level yet), then that peer (or its session) vanished -> PeerLeft -> code 3. The lobby is visible only ~1 s because the transition 1->3/4 happens within a few frames after the first foreign packet.
3. **[F]** In **Relay server mode** (socom.cc has `data_mode: AemuPostoffice` in metadata.ppsspp.org/adhoc-servers.json; `AdhocServerRelayMode=0` = Auto => relay) every PDP create/send/recv goes through `pdp_*_postoffice` (sceNetAdhoc.cpp l.696-960) which opens its own **synchronous** TCP session to socom.cc (`pdp_create_v4`, port AEMU_POSTOFFICE_PORT) on the game thread. Failure/slow link => OSD "Failed connecting to relay server" and, after **15 s** of continuous failure (`RELAY_FAILURE_DISABLE_THRESHOLD_SEC`), `relayDisabled=true` => `PdpCreate` returns ERROR_NET_NO_SPACE => the game's socket handle is -1 (`+0x1a8`) and it silently stops receiving (`-1 < +0x1a8` test in `FUN_000eec2c`). Combined with blocking sends this explains "Communicating with network" freezing.
4. **[H]** The 1-2 minutes of "Accessing network": Init login 5 s + up to 5 Connect attempts x 5 s of blocked game thread (section 3), each re-login re-doing DNS/TCP to socom.cc (friendFinder's `initNetwork` waits `adhocDefaultTimeout` = 5 s per attempt) - consistent with a slow/lossy path to the server; UPnP port-mapping activity (EnableUPnP=True, `UPnP_Add` per PDP socket, l.2222) is an additional possible stall source on PdpCreate [H, unverified].
5. **[F]** If the server TCP drops while connected, friendFinder marks all friends timed out and on re-login **silently resets `adhocctlState` to DISCONNECTED** (proAdhoc.cpp ~l.1405-1420) without posting a DISCONNECT event; the game (which only polls state in `check_errors`) then keeps believing it is connected while the broadcast has no peers. [F: PPSSPP behaviour, H: relevance].
6. Not an issue-#13289 style PDP-recv timing problem: this game's PDP path is non-blocking-tolerant (recv loop, 255-byte reads, 35 ms resend, 30 s dead) - but note 255-byte PdpRecv buffer vs. relay datagram sizes: PPSSPP returns the datagram truncated/`SCE_NET_ADHOC_ERROR_NOT_ENOUGH_SPACE`-style only if the sender exceeds 255 bytes; the game's own packets (<=0xd8 + headers) fit [F].

## D. Fix (PPSSPP side), ranked

1. **Isolate from the public group**: do solo/two-instance tests only on a private server: `proAdhocServer=localhost`, `EnableAdhocServer=True` (only the first instance), `AdhocServerRelayMode` forced off (P2P), `EnableUPnP=False`. With localhost there are no ghost peers and no relay; if the "lost" error disappears, cause C2/C3 is confirmed.
2. **Online with a friend**: use a *private* server (host runs the built-in server and forwards TCP 27312 + the UDP range 10000+; friend sets proAdhocServer=host IP) instead of socom.cc, or at least a relay-less server. Same PPSSPP version 1.20.4 on both (issue #23204 regression in newer dev builds).
3. If relay must be used: set `AdhocServerRelayMode` explicitly to **off** (P2P) in the owner's ini for LAN/forwarded play; on relay expect blocking stalls when the server is slow. Keep `MinTimeout=0`, `ForcedFirstConnect=False` (irrelevant to this PDP-only game).
4. Always restart PPSSPP between attempts and wait >=40 s for the first connect (section 6).

## E. Minimal BOOT.BIN patch options (copy only; untested [H]; file offset = vaddr + 0x74)

| # | Purpose | vaddr | bytes (before -> after) | file off |
|---|---|---|---|---|
| G1 | **Private lobby group** so strangers/ghosts on a shared server never see you (both players patch the same 8 chars, [0-9A-Za-z] only, NUL stays) | 0x0023979c `STARWARS\0` | `53 54 41 52 57 41 52 53` -> e.g. `4c 53 57 32 54 45 53 54` ("LSW2TEST") | 0x239810 |
| G2 | Ignore "Connection to other player lost" (code 3) so a transient/ghost PeerLeft does not abort | 0x00208c4c `jal 0x00207120` | `48 1c 08 0c` -> `00 00 00 00` | 0x208cc0 |
| G3 | Same for code 4 (peer left while joining) | 0x00208ca8 `jal 0x00207120` | `48 1c 08 0c` -> `00 00 00 00` | 0x208d1c |
| G4 | Longer dead timeout (30 s -> ~17 min); only affects the log-only PeerDead and the hello cadence | 0x00206b74 `li a0,0x7530` | `30 75 04 34` -> `10 00 04 3c` (lui a0,0x10) | 0x206be8 |

G1 is the real fix for the ghost-peer hypothesis; G2/G3 only mask the symptom (the game may then sit in a half-started state 4 with no peer). G4 is optional and not needed for error 3 (timeouts do not raise it). Delay-slot instructions at 0x208c50/0x208cac (`li a2,3/4`) are harmless.

## F. One short live test (when emulator use is allowed)

Single instance, sceNet log level Debug, owner's current ini, go Wireless Lobby -> Create Game, record these lines and timings:
1. `sceNetAdhocctlConnect(STARWARS)` -> `Incoming OPCODE_CONNECT_BSSID` (note seconds between them: that is the "accessing network" delay) and OSD "Failed to connect to Adhoc Server / DNS Error / relay" messages.
2. At the moment the lobby flickers: look for `OPCODE_CONNECT` (peer list) / "Incoming OPCODE_*" **peer arrival lines naming another MAC**, `sceNetAdhocPdpRecv` returning data with a foreign sender MAC, and `sceNetAdhocPdpCreate` result (ERROR_NET_NO_SPACE = relay disabled).
3. Repeat with `proAdhocServer=localhost`, relay off. Expected: no foreign MAC, no error 3, host sits in lobby state 1 indefinitely. If error 3 still appears on localhost with one instance, then the cause is internal (stale lobby object / `+0x38`), and G2 is the pragmatic patch.
