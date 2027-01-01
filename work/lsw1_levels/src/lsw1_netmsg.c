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
 * The console that waits for the other one, in a level (main loop 0xf58e0) or at its start (barrier 0x208034), draws
 * nothing, for up to 20 s (net_fix.c N6): after NW_AFTER_MS net_waiting puts "Waiting for the other player..." on the
 * standing picture, and when the connection is lost meanwhile that instead.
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
extern volatile u32 GAME_adhoc_state;       /* 0x0025b1a0 ad-hoc wrapper: 0 idle, 2 connecting, 3 connected, 4 disconnecting */
extern int  GAME_adhoc_connect(const void *group);   /* 0x00055138 joins this group: wrapper 2 and then 3; < 0 = refused */
extern void GAME_net_set_error(void *session, const char *msg, u32 code);   /* 0x00207120 */
extern u32  GAMENM_manager;                 /* 0x0034b738 the network manager object */
extern void GAMENM_open_socket(void *manager);      /* 0x000ee068 opens the PDP socket if +0x188 is set */
extern volatile u32 GAMENM_asked;           /* 0x0025d1ac host: counts down after a player's request to join */
extern u32  GAME_adhoc_disconnect(void);    /* 0x000551cc leaves the network, wrapper 4 and then 0 */
extern u32  GAME_net_time_ms(void);         /* 0x000f25d0 */
int net_ppsspp(void);                       /* net_fix.c */
extern volatile u32 net_ctl_other;          /* net_fix.c */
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
#define NM_GAVE_UP (GAME_net_session[0x30 / 4])     /* net_fix.c N3 sets 5: a join without an answer for NET_ANSWER_MS */
#define NM_OPEN    (GAME_net_session[0x04 / 4])     /* the session exists: 0 after its shutdown 0x206c14 */
#define NM_ERROR   (GAME_net_session[0x54 / 4])     /* 1..5 as above */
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
#define T_VERSION    367     /* A player here has another version or another disc. */
/* LSW2's own */
#define T_LOST       1509    /* Connection to network lost */
#define T_WLAN_OFF   1518    /* WLAN switch off */
#define T_LEAVING    1514    /* Disconnecting from network... */
#define T_OTHER_LOST 1528    /* Connection to other player lost. */
#define T_CONNECTING 1510    /* Connecting to host... (LSW2 has it but never shows it) */

static u32 nc_tries;                        /* the network check below is joining again */
static int nm_lost(void) { return NM_NET == 1 && NM_NETWANT == 1 && NM_ADHOC != 3 && !nc_tries; }

static void nm_text(u32 *regs, u32 id)      /* the draw call's string */
{
    if (GAMEC_text_ptrs[id]) regs[4] = GAMEC_text_ptrs[id];
}

/* a lobby of another version is there (net_fix.c ctl_scan, at every join of the lobby's group, so every 30 s while nobody is found):
 * its players and this one cannot see each other.  In turns with the usual line, 4 s each */
static u32 nm_or_version(u32 id) { return net_ctl_other && (GAME_net_time_ms() >> 12 & 1) && GAMEC_text_ptrs[T_VERSION] ? T_VERSION : id; }

void lsw1_netmsg_host_pre(u32 *regs)        /* wrap 0x0010e100: state 1 */
{
    nm_text(regs, nm_lost() ? T_LOST : nm_or_version(T_WAITING));
}

static u32 nm_error_text(void)              /* the session has ended: as the lobby's error screen */
{
    u32 e = NM_ERROR;
    return e == 1 ? T_WLAN_OFF : e == 3 ? T_OTHER_LOST : e == 4 ? T_NOT_JOINED : e == 5 ? T_SLEEP : T_LOST;
}

void lsw1_netmsg_joined_pre(u32 *regs)      /* wrap 0x0010e1d4: states 3 and 4; lost while the save block was sent: the screen stays */
{                                           /* in that state until the next level is there */
    nm_text(regs, NM_WANT == 5 ? nm_error_text() : NM_STATE == 3 ? T_JOINED : T_CONNECTED);
}

/* wrap 0x0010dcd4 (the lobby's update 0x10dca0: jal 0x208eb8, the network update): is the ad-hoc server still there?
 * PPSSPP only; the real system reports a lost network itself, and joining again there takes seconds and may split a group.
 * While nobody can be interrupted (a list without games, or hosting without a request) the network is left and joined
 * again: every NC_EVERY_MS, and at once when the last game of the list is gone, as it is when the server was the host's.
 * The session stays "in network 1" (+0x28) all the time: a player who joins in that moment is handled as ever, leaving the
 * lobby waits for the wrapper (0x206c14), and 0x207164 does nothing by itself.  With the server alive it takes about 2 s,
 * the state (hosting, list) and the socket stay, and nothing is shown.  The server is gone when it refused NC_TRIES joins,
 * or did not take one for 5 s so often, or left one without an answer for 30 s (net_fix.c N3, N7: the calls to PPSSPP are made
 * by another thread, the lobby goes on meanwhile).  An answer that is only late changes nothing. */
#define NC_EVERY_MS  30000u
#define NC_TRIES     3u
static u32 nc_since, nc_games;              /* nc_tries: 0 none, else joining again, 1 + the tries so far */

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
        else { nc_tries++; GAME_adhoc_connect((const void *)(GAME_net_session + 0x6c / 4)); return; }
    }
    gone = NM_STATE == 2 && nc_games && !NM_GAMES;
    nc_games = NM_STATE == 2 ? NM_GAMES : 0;
    if (NM_NET != 1 || NM_NETWANT != 1 || NM_ADHOC != 3 || GAME_adhoc_state != 3 || NM_STATE != NM_WANT || GAMENM_joining || GAMENM_asked ||
        !(NM_STATE == 1 || (NM_STATE == 2 && !NM_GAMES && GAMENM_link == 1))) { nc_since = 0; return; }
    now = GAME_net_time_ms();
    if (!nc_since) nc_since = now ? now : 1;
    if (!gone && now - nc_since < NC_EVERY_MS) return;
    nc_since = 0;
    if (!net_ppsspp()) return;
    nc_tries = 1; NM_GAVE_UP = 0;
    GAME_adhoc_disconnect();
}

/* ---- the way out ----------------------------------------------------------------------------------------------------
 * LSW2 leaves the network in three places, each of them starts the shutdown and calls the network update until the session is gone,
 * without a picture: Back on the list (0x10ddd8), Back on the error screen (0x10df40), and Quit in a game with another player
 * (0x10d3c8).  That is as long as the ad-hoc server needs, or 15 s for the last messages to a partner who no longer answers.  Here
 * (menu table 0x24a794, 0x24a778) every frame does one network update instead, the lobby says "Disconnecting from network...",
 * and what follows LSW2's loop comes when the session is gone. */
extern void GAMENM_lobby_update(u32 *menu);      /* 0x0010dca0 */
extern void GAMENM_net_update(void);             /* 0x00208eb8 */
extern void GAMENM_shutdown(void);               /* 0x00208ed8 */
extern void GAMENM_lobby_close(void);            /* 0x0010dc2c */
extern void GAME_sound(const char *name, int zero);   /* 0x0009c9fc */
extern void GAMEPD_unpause(int);                 /* 0x000f49ac */
extern int  GAME_sceKernelDelayThread(u32 usec); /* 0x002187e8 */
extern volatile u32 GAMENM_lobby_state;          /* 0x0025d714 the state the draw 0x10dfc0 goes by */
extern volatile u32 GAMENM_paused;               /* 0x0025c258 1: the lobby was opened from the pause menu */
extern volatile float GAMENM_title_fade;         /* 0x0025c2a8 */
extern volatile u32 GAMENM_bfc8;                 /* 0x0025bfc8 0xf4644 sets it 0 */
extern void GAMENM_quit_update(u32 *menu);       /* 0x0010d33c the quit confirm's update; menu +0x34 = 0 Yes */
extern void GAMEPD_exit_to(int area);            /* 0x0010ac90 */
extern volatile u32 GAME_hub_busy_a;             /* 0x0025c060 */
extern unsigned char *volatile GAME_level_ptr;   /* 0x0025c4a0 +0x120 level number, 0x1c = the hub */
#define NM_COOP    (GAME_net_session[0x3c / 4])     /* a game with another player is on (0x209094); 0x206cc0 clears it */
extern void GAMENM_fade_start(void);             /* 0x001e5928 */
extern volatile float GAMEI_fade;                /* 0x0025cf80 1 = black, the level can be left (0xf64f0) */
extern volatile u32 GAMENM_fade_a, GAMENM_fade_b; /* 0x0025cf98, 0x0025cf94 what the fade-in does */
extern volatile s32 GAMEA2_prev_area_id;         /* 0x0025c424 the level left last */
extern volatile u32 GAMENM_same_level;           /* 0x0025c43c the same level again: a slower fade-in (0x1e5ba4) */
extern void GAME_menu_clear(void);               /* 0x000c268c */
extern void bh_crowd_frame(u32 *regs);
void lsw1_hub_speeder_left(void);                /* lsw1_crowd.c */
extern volatile u32 GAMENM_frame;                /* 0x0025df0c +1 on every round of the main loop */
static u32 nm_leaving;                           /* 1 from the list, 2 from the error screen, 3 that in a game: to the title, as LSW2 */

static u32 nm_step(void)                         /* one step of the shutdown; 1 = the session is gone */
{
    GAMENM_net_update();
    GAME_sceKernelDelayThread(500);              /* as LSW2's lobby update */
    return !NM_OPEN;
}

/* A way out goes on only from one frame to the next: when the menu was closed or covered in between, it is over (the session closes
 * all the same as soon as somebody updates it), and nothing is answered for the player when a menu of that kind opens again. */
static u32 nm_quitting;
static u32 nm_seen[2];                           /* the last round of the list's update, of the quit confirm's */
static void nm_same_menu(u32 k)
{
    if (GAMENM_frame - nm_seen[0] > 1) nm_leaving = 0;
    if (GAMENM_frame - nm_seen[1] > 1) nm_quitting = 0;
    nm_seen[k] = GAMENM_frame;
}

/* A join sends both players to the Cantina, each from his own hub; LSW2 has one, here one of them may be in the Diner.  What the game does on the way
 * depends on where it comes from, and both have to do the same on the same frame, or one waits for buttons that nobody sends (lost after 20 s) or
 * they drift apart.  So the first level change of a session is one and the same on both, close to LSW2's from the Cantina to the Cantina: black at
 * once, the Cantina is the level left, "the same level again" is set (LSW2 leaves that at 0 in an area with flag 0x40, 0x1264e8). */
static u32 nm_met;                               /* the session's first change: 0 to come, 1 under way, 2 over */
void lsw1_fade_start(void)                       /* jal 0x000f58cc: the fade before a level change begins (0x1e5928) */
{
    GAMENM_fade_start();
    if (!NM_COOP || nm_met) return;
    nm_met = 1;
    bh_crowd_frame(0);                           /* a character still being loaded would hold this console back (bh_crowd.c) */
    GAMEI_fade = 1.0f; GAMENM_fade_a = GAMENM_fade_b = 0;      /* black at once; the zeros as 0x1e5a4c..0x1e5a5c, for an area with flag 0x40 */
}

void lsw1_level_from(void)                       /* jal 0x000f7000: between two levels, the old one is noted (0xf6b24) */
{
    if (nm_met == 1) { nm_met = 2; GAMEA2_prev_area_id = 0xb0; GAMENM_same_level = 1; }
    lsw1_hub_speeder_left();
    GAME_menu_clear();
}

void lsw1_lobby_update(u32 *menu)
{
    u32 how;
    if (!NM_COOP) nm_met = 0;
    nm_same_menu(0);
    if (!nm_leaving) {
        if ((NM_STATE != 2 && NM_STATE != 5) || !menu[0x6c / 4] || (NM_STATE == 2 && menu[0x68 / 4]) || !NM_OPEN) { GAMENM_lobby_update(menu); return; }
        nm_leaving = NM_STATE == 2 ? 1 : NM_COOP ? 3 : 2; nc_tries = 0;
        GAME_sound("menuBack", 0);
        GAMENM_shutdown();
    }
    GAMENM_lobby_state = 0;                      /* its text: lsw1_netmsg_joining_pre */
    if (!nm_step()) return;
    how = nm_leaving; nm_leaving = 0;
    GAMENM_title_fade = 0.0f;
    if (how == 1 && GAMENM_paused) { GAMEPD_unpause(0); GAMENM_paused = 0; }
    if (how != 1) NM_WANT = 0;                   /* 0x209074(0) */
    GAMENM_lobby_close();
    GAMENM_bfc8 = 0;
    if (how == 3) GAMEPD_exit_to(0xc2);
    else if (how == 2 && GAMENM_paused) { GAMEPD_unpause(0); GAMENM_paused = 0; }
}

/* the quit confirm: Yes in the hub with a session open.  Both consoles get here on the same frame, each closes its own; the menu stays
 * and takes no buttons meanwhile, then LSW2's update does the rest: its loop ends at once. */
void lsw1_quit_update(u32 *menu)
{
    nm_same_menu(1);
    if (!nm_quitting) {
        if (!menu[0x68 / 4] || menu[0x34 / 4] || GAME_hub_busy_a || !GAME_level_ptr || *(volatile u32 *)(GAME_level_ptr + 0x120) != 0x1c || !NM_OPEN) {
            GAMENM_quit_update(menu); return;
        }
        nm_quitting = 1;
    }
    GAMENM_shutdown();                           /* (each time, as LSW2's loop) */
    if (!nm_step()) return;
    nm_quitting = 0;
    menu[0x34 / 4] = 0; menu[0x68 / 4] = 1;
    GAMENM_quit_update(menu);
}

/* jal 0x001d8884: START of the player who paused closes all menus (0xf49ac), whatever they are doing; LSW2 leaves that out only in session
 * state 5.  Here also while the network is being left. */
u32 lsw1_start_state(void)
{
    return (nm_leaving && GAMENM_frame - nm_seen[0] <= 1) || (nm_quitting && GAMENM_frame - nm_seen[1] <= 1) ? 5 : NM_STATE;
}

void lsw1_netmsg_joining_pre(u32 *regs)     /* wrap 0x0010e0a8: state 0 */
{
    if (nm_leaving) nm_text(regs, T_LEAVING);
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
    u32 s = GAMEC_text_ptrs[lost ? T_LOST : join ? T_CONNECTING : nm_or_version(T_SEARCHING)];
    if (!s || (regs[2] && !join && !lost)) return;
    nm_line(s, NM_LIST_Y(regs[2]));
}

/* ---- lost while a level change is under way ----------------------------------------------------------------------------
 * jal 0x000f6630 (main loop, session state 5; was jal 0xf45c0): LSW2 opens the lobby with the error, which pauses the game.  A change
 * that has already been asked for then never comes, because the loop is not left while the game is paused (0xf64d8), and the
 * lobby takes no buttons, because the picture has faded: only HOME helped.  So: the change first, the error in the new level. */
extern void GAMENM_open_error(void);             /* 0x000f45c0 */
extern volatile int GAME_next_level;             /* 0x0025c420 -1 = none */
extern volatile int GAMENM_next_level2;          /* 0x0025c2dc -1 = none; the loop asks for both */
void lsw1_netlost(void)
{
    if (!GAMENM_bfc8 && (GAME_next_level & GAMENM_next_level2) != -1) return;
    GAMENM_open_error();
}

/* ---- waiting for the other console ------------------------------------------------------------------------------------
 * net_fix.c net_sleep_watch, in the main loop's wait for the other one's input (0xf6608) and in the barriers before and after a level is
 * loaded (0x208034): ms = how long it has lasted, 0 = it begins.  All of them are between two frames: the last one is finished
 * and handed over, nothing of the next has begun.  Two pictures go through the engine's own frame end 0x2f384, without the frame
 * timing around it (0x8a3c), so the game's clock knows nothing of them: the first puts the last frame on the screen (0x42380
 * copies the draw buffer) and draws the text onto it, the second puts that on the screen and draws nothing.  When the game goes
 * on it is shown for one frame more. */
#define NW_AFTER_MS  1500u
#define NW_Y         (-0.5f)                /* above the bottom edge: menus and "the host is saving" are in the middle */
static u32 nw_shown;                        /* the text of this wait */

static void nw_call(void (*fn)(void), float f, u32 i0, u32 i1)
{
    nm_a.f[0] = f; nm_a.i[0] = i0; nm_a.i[1] = i1;
    bh_call((void *)fn, &nm_a, &nm_r);
}

static __attribute__((noinline)) void nw_show(u32 s, u32 clear)
{
    GAMENM_draw_begin();
    nw_call(GAMENM_section_begin, 0.0f, 0xffffffffu, 0);
    GAMENM_hud_font();
    nw_call(GAMENM_hud_light, 1.0f, 0, 0);
    nw_call(GAMENM_section_clear, 1.0f, clear, 0);
    nm_line(s, NW_Y);
    GAMENM_section_end();
    nw_call(GAMENM_present, 0.0f, 0xffffffffu, 0);
    nw_call(GAMENM_present, 0.0f, 0xffffffffu, 0);
}

void net_waiting(u32 ms)
{
    u32 id = 0;
    if (!ms) nw_shown = 0;
    if (NM_STATE != 3 && NM_STATE != 4) return;
    if (NM_WANT == 5) id = nm_error_text();
    else if (ms >= NW_AFTER_MS) id = T_WAIT_OTHER;
    if (!id || id == nw_shown || !GAMEC_text_ptrs[id]) return;
    nw_show(GAMEC_text_ptrs[id], nw_shown ? 0xb00 : 0xe00);   /* a second text: on black, the first is part of the picture */
    nw_shown = id;
}
