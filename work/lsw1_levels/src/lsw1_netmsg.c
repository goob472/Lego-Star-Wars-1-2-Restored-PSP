/* lsw1_netmsg.c - the Wireless Lobby says what is really happening (#209).
 *
 * The lobby screen (draw 0x10dfc0) picks one text by the session's state (0x3acdf8 +0x20).  LSW2's choice:
 *   0 joining the ad-hoc network   1508 "Connecting to network..."          right, kept
 *   1 hosting, nobody there yet    1512 "Accessing network..."              wrong: the network is up, a player is missing
 *   2 list of games                only "Create Game" + the games found; nothing about the search, nor (for up to 10 s)
 *                                  that a join is under way
 *   3 host: a player has joined    1513 "Communicating with network..."     vague
 *   4 client: the host accepted    1513, the same
 *   5 error 1 WLAN switch off      1518, right, kept
 *     error 2 no network           1517 "Connect to network failed", right, kept
 *     error 3 the player is gone   1528 "Connection to other player lost.", right, kept
 *     error 4 not joined           1515 "You have been rejected from the host": the host refused, or left, or did not
 *                                  answer for about 10 s (0x2075f0, 0xee580): one code for all three
 *     error 5 sleep mode           1509 "Connection to network lost": only the power callback 0x4d57c raises it
 * Network lost while hosting or searching: LSW2 kept its text for ever (no error is raised then) -> now 1509.  The game
 * only notices it by an error event (0x54ff0).  When PPSSPP loses its ad-hoc server there is none, and the state it reports
 * stays "connected" (v1.20.4, proAdhoc.cpp friendFinder), so lsw1_netcheck_pre joins the network again now and then.
 *
 * In a level the console that waits for the other one's input (main loop 0xf58e0) draws nothing, for up to 20 s
 * (net_fix.c N6): after NW_AFTER_MS lsw1_netwait_pre puts "Waiting for the other player..." on the standing picture.
 *
 * No game message changes and nothing of the game's simulation is written, so consoles with and without this play
 * together.  The new texts are src/text_netmsg.json (installed as text
 * ids by lsw1_install.py); without them LSW2's own text stays. */
#include "bh.h"
#include "bh_abi.h"

extern u32 GAMEC_text_ptrs[];               /* 0x0036ef68 text id -> loaded string */
extern volatile u32 GAME_net_session[];     /* 0x003acdf8 session object */
extern volatile u32 GAMENM_joining;         /* 0x0025d1a4 1 from choosing a game in the list until the host accepts */
extern volatile u32 GAMENM_link;            /* 0x0034b8bc network manager: 1 idle, 2 asking to join, 3 in a session */
extern void GAMENM_devctl(void);            /* 0x00218928 sceIoDevctl (dev, cmd, in, inlen, out, outlen) */
extern volatile u32 GAME_adhoc_state;       /* 0x0025b1a0 ad-hoc wrapper: 0 idle, 2 connecting, 3 connected, 4 disconnecting */
extern int  GAME_adhoc_connect(const void *group);   /* 0x00055138 joins this group: wrapper 2 and then 3; < 0 = refused */
extern void GAME_net_set_error(void *session, const char *msg, u32 code);   /* 0x00207120 */
extern u32  GAMENM_manager;                 /* 0x0034b738 the network manager object */
extern void GAMENM_open_socket(void *manager);      /* 0x000ee068 opens the PDP socket if +0x188 is set */
extern volatile u32 GAMENM_asked;           /* 0x0025d1ac host: counts down after a player's request to join */
extern u32  GAME_adhoc_disconnect(void);    /* 0x000551cc leaves the network, wrapper 4 and then 0 */
extern u32  GAME_net_time_ms(void);         /* 0x000f25d0 */
extern volatile u32 GAME_frame_counter;     /* 0x0025c0e4 +1 after each co-op frame wait */
extern void GAMENM_draw_begin(void);        /* 0x0002238c start of the frame's vertex buffers (all that NuFrameBegin 0x88a0 does) */
extern void GAMENM_section_begin(void);     /* 0x0001dd98 (-1) */
extern void GAMENM_section_clear(void);     /* 0x0001dd50 (1.0, what, colour): 0xe00 = all but the picture */
extern void GAMENM_section_end(void);       /* 0x0001ddcc */
extern void GAMENM_hud_font(void);          /* 0x000c8fc8 as the HUD's draw 0xf5024 does before its texts */
extern void GAMENM_hud_light(void);         /* 0x001d488c (1.0) the same */
extern void GAMENM_present(void);           /* 0x0002f384 (-1): shows the picture drawn last, then draws the sections */
extern void GAME_text_draw(void);           /* 0x000c8350 (x,y,z,sx,sy,sz,size, str,0,r,g,b,1,0,0, alpha[stack]) */

#define NM_STATE   (GAME_net_session[0x20 / 4])     /* 0..5 as above */
#define NM_WANT    (GAME_net_session[0x24 / 4])     /* the state it is on its way to */
#define NM_NET     (GAME_net_session[0x28 / 4])     /* the network this console is in: 1 = the lobby's */
#define NM_NETWANT (GAME_net_session[0x2c / 4])     /* the network it wants: 0 while an error or the way out closes it */
#define NM_GAVE_UP (GAME_net_session[0x30 / 4])     /* net_fix.c N3 sets 5: a connect without an answer for 10 s */
#define NM_SOCK    (((volatile int *)&GAMENM_manager)[0x1a8 / 4])   /* the PDP socket, -1 none */
#define NM_SOCK_CLOSED (((volatile int *)&GAMENM_manager)[0x188 / 4])   /* 1: 0xee068 may open one */
#define NM_GAMES   (GAME_net_session[0x82c / 4])    /* games in the list */
#define NM_ADHOC   (GAME_net_session[0x68 / 4])     /* ad-hoc wrapper: 3 = connected */

/* height of the list screen's line: between the list (rows of about 0.1 around the middle) and the title at -0.67 */
#define NM_LIST_Y(games)  ((games) > 4 ? -0.52f : -0.35f)

/* text_netmsg.json */
#define T_WAITING    360     /* Waiting for a player to join... */
#define T_SEARCHING  361     /* Searching for games... */
#define T_JOINED     362     /* A player joined. Starting the game... */
#define T_CONNECTED  363     /* Connected to host. Starting the game... */
#define T_NOT_JOINED 364     /* Could not join the game. */
#define T_SLEEP      365     /* Connection lost: the system entered sleep mode. */
#define T_WAIT_OTHER 366     /* Waiting for the other player... */
/* LSW2's own */
#define T_LOST       1509    /* Connection to network lost */
#define T_CONNECTING 1510    /* Connecting to host... (LSW2 has it but never shows it) */

static u32 nc_tries;                        /* the network check below is joining again */
static int nm_lost(void) { return NM_NET == 1 && NM_NETWANT == 1 && NM_ADHOC != 3 && !nc_tries; }

static void nm_text(u32 *regs, u32 id)      /* the draw call's string */
{
    if (GAMEC_text_ptrs[id]) regs[4] = GAMEC_text_ptrs[id];
}

void lsw1_netmsg_host_pre(u32 *regs)        /* wrap 0x0010e100: state 1 */
{
    nm_text(regs, nm_lost() ? T_LOST : T_WAITING);
}

void lsw1_netmsg_joined_pre(u32 *regs)      /* wrap 0x0010e1d4: states 3 and 4 */
{
    nm_text(regs, NM_STATE == 3 ? T_JOINED : T_CONNECTED);
}

/* wrap 0x0010dcd4 (the lobby's update 0x10dca0: jal 0x208eb8, the network update): is the ad-hoc server still there?
 * PPSSPP only; the real system reports a lost network itself, and joining again there takes seconds and may split a group.
 * While nobody can be interrupted (a list without games, or hosting without a request) the network is left and joined
 * again: every NC_EVERY_MS, and at once when the last game of the list is gone, as it is when the server was the host's.
 * The session stays "in network 1" (+0x28) all the time: a player who joins in that moment is handled as ever, leaving the
 * lobby waits for the wrapper (0x206c14), and 0x207164 does nothing by itself.  With the server alive it takes about 2 s,
 * the state (hosting, list) and the socket stay, and nothing is shown.  NC_TRIES: PPSSPP answers "busy" for a moment after
 * a disconnect; a try at a closed server stands still for up to 5.5 s, the ones after it return at once; a server that does not
 * answer at all: net_fix.c N3 gives up after 10 s. */
#define NC_EVERY_MS  30000u
#define NC_AGAIN_MS  300u
#define NC_TRIES     4u
static u32 nc_since, nc_games, nc_last, nc_pc;   /* nc_tries: 0 none, else joining again, 1 + the tries so far */

static int nc_ppsspp(void)
{
    static bh_args a; static bh_ret r;
    if (!nc_pc) {
        a.i[0] = (u32)"kemulator:"; a.i[1] = 3;             /* EMULATOR_DEVCTL__IS_EMULATOR; an unknown device elsewhere */
        r.v0 = ~0u; bh_call((void *)GAMENM_devctl, &a, &r);
        nc_pc = r.v0 == 0 ? 1 : 2;
    }
    return nc_pc == 1;
}

/* regs only for the wrap; GAME_adhoc_connect / _disconnect overwrite s0 / s1 (tools/check_clobbers.py): last thing each time */
void lsw1_netcheck_pre(u32 *regs)
{
    u32 now, gone;
    (void)regs;
    if (NM_STATE == 0) nc_tries = 0;                        /* the lobby has just been opened */
    if (nc_tries) {
        if (GAME_adhoc_state == 3) {                        /* back in it */
            nc_tries = 0;
            if (NM_SOCK < 0 && !NM_SOCK_CLOSED) {           /* Create Game or Back right after the disconnect: PPSSPP makes no */
                NM_SOCK_CLOSED = 1; GAMENM_open_socket(&GAMENM_manager); return;   /* socket then, and 0xee068 does not retry */
            }
        }
        else if (GAME_adhoc_state != 0 || NM_WANT == 5 || NM_NETWANT == 0) return;
        else if (nc_tries > NC_TRIES || NM_GAVE_UP >= 5) { GAME_net_set_error((void *)GAME_net_session, "", 2); return; }
        else {
            now = GAME_net_time_ms();
            if (nc_tries > 1 && now - nc_last < NC_AGAIN_MS) return;
            nc_last = now; nc_tries++;
            GAME_adhoc_connect((const void *)(GAME_net_session + 0x6c / 4));
            return;
        }
    }
    gone = NM_STATE == 2 && nc_games && !NM_GAMES;
    nc_games = NM_STATE == 2 ? NM_GAMES : 0;
    if (NM_NET != 1 || NM_NETWANT != 1 || NM_ADHOC != 3 || GAME_adhoc_state != 3 || NM_STATE != NM_WANT || GAMENM_joining || GAMENM_asked ||
        !(NM_STATE == 1 || (NM_STATE == 2 && !NM_GAMES && GAMENM_link == 1))) { nc_since = 0; return; }
    now = GAME_net_time_ms();
    if (!nc_since) nc_since = now ? now : 1;
    if (!gone && now - nc_since < NC_EVERY_MS) return;
    nc_since = 0;
    if (!nc_ppsspp()) return;
    nc_tries = 1; NM_GAVE_UP = 0;
    GAME_adhoc_disconnect();
}

void lsw1_netmsg_failed_pre(u32 *regs)      /* wrap 0x0010e2a4: error 2 */
{
    if (nc_tries) nm_text(regs, T_LOST);    /* it was connected before; else LSW2's "Connect to network failed" */
}

void lsw1_netmsg_notjoined_pre(u32 *regs) { nm_text(regs, T_NOT_JOINED); }  /* wrap 0x0010e374: error 4 */
void lsw1_netmsg_sleep_pre(u32 *regs)     { nm_text(regs, T_SLEEP); }       /* wrap 0x0010e3dc: error 5 */

static bh_args nm_a;
static bh_ret  nm_r;

static void nm_line(u32 s, float y)         /* one centred line, size and width of the other states' text */
{
    nm_a.f[0] = 0.0f; nm_a.f[1] = y; nm_a.f[2] = 1.0f;
    nm_a.f[3] = nm_a.f[4] = nm_a.f[5] = 0.6f; nm_a.f[6] = 1.7f;
    nm_a.i[0] = s; nm_a.i[1] = 0; nm_a.i[2] = nm_a.i[3] = nm_a.i[4] = 0xff; nm_a.i[5] = 1; nm_a.i[6] = nm_a.i[7] = 0;
    nm_a.stk[0] = 0x80;
    bh_call((void *)GAME_text_draw, &nm_a, &nm_r);
}

/* wrap 0x0010e12c (state 2: jal 0x208f74, how many games were found): one line between the list and the title.
 * "Searching" only while the list has no game: then the search has shown its result.  The join lasts until the state is 4:
 * GAMENM_joining until the host accepts, then GAMENM_link 3 for the moment until its first message. */
void lsw1_netmsg_list_post(u32 *regs)
{
    u32 join = GAMENM_joining || GAMENM_link == 3, lost = nm_lost();
    u32 s = GAMEC_text_ptrs[lost ? T_LOST : join ? T_CONNECTING : T_SEARCHING];
    if (!s || (regs[2] && !join && !lost)) return;
    nm_line(s, NM_LIST_Y(regs[2]));
}

/* wrap 0x000f6600 (the main loop's wait for the other console: jal 0x208eb8, the network update, then 5 us of sleep).
 * Between two frames: the last one is finished and handed over, nothing of the next has begun.  Two pictures go through the
 * engine's own frame end 0x2f384, without the frame timing around it (0x8a3c), so the game's clock knows nothing of them:
 * the first puts the last frame on the screen (0x42380 copies the draw buffer) and draws the text onto it, the second puts
 * that on the screen and draws nothing.  When the game goes on it is shown for one frame more. */
#define NW_AFTER_MS  1500u
#define NW_Y         (-0.5f)                /* above the bottom edge: menus and "the host is saving" are in the middle */
extern volatile unsigned char GAME_sync_local;   /* 0x0025d199 +1 after each level barrier: the frame counter starts again */
static u32 nw_frame, nw_calls, nw_since, nw_done;

static void nw_call(void (*fn)(void), float f, u32 i0, u32 i1)
{
    nm_a.f[0] = f; nm_a.i[0] = i0; nm_a.i[1] = i1;
    bh_call((void *)fn, &nm_a, &nm_r);
}

static __attribute__((noinline)) void nw_show(u32 s)
{
    GAMENM_draw_begin();
    nw_call(GAMENM_section_begin, 0.0f, 0xffffffffu, 0);
    GAMENM_hud_font();
    nw_call(GAMENM_hud_light, 1.0f, 0, 0);
    nw_call(GAMENM_section_clear, 1.0f, 0xe00, 0);
    nm_line(s, NW_Y);
    GAMENM_section_end();
    nw_call(GAMENM_present, 0.0f, 0xffffffffu, 0);
    nw_call(GAMENM_present, 0.0f, 0xffffffffu, 0);
}

void lsw1_netwait_pre(u32 *regs)
{
    u32 now, frame = GAME_frame_counter ^ (u32)GAME_sync_local << 24;
    (void)regs;
    if (frame != nw_frame) { nw_frame = frame; nw_calls = nw_since = nw_done = 0; return; }
    if (nw_done || (nw_calls++ & 15)) return;       /* the clock on every 16th round of a longer wait only */
    now = GAME_net_time_ms();
    if (!nw_since) { nw_since = now ? now : 1; return; }
    if (now - nw_since < NW_AFTER_MS) return;
    nw_done = 1;
    if (GAMEC_text_ptrs[T_WAIT_OTHER]) nw_show(GAMEC_text_ptrs[T_WAIT_OTHER]);
}
