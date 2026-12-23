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
 * Network lost while hosting or searching: LSW2 kept its text for ever (no error is raised then) -> now 1509, if the
 * ad-hoc layer reports it (an error event, 0x54ff0; PPSSPP may lose its server without one).
 *
 * Only the string of the draw calls changes, plus one line on the list screen.  Nothing is sent and no state is
 * written, so consoles with and without this play together.  The new texts are src/text_netmsg.json (installed as text
 * ids by lsw1_install.py); without them LSW2's own text stays. */
#include "bh.h"
#include "bh_abi.h"

extern u32 GAMEC_text_ptrs[];               /* 0x0036ef68 text id -> loaded string */
extern volatile u32 GAME_net_session[];     /* 0x003acdf8 session object */
extern volatile u32 GAMENM_joining;         /* 0x0025d1a4 1 from choosing a game in the list until the host accepts */
extern volatile u32 GAMENM_link;            /* 0x0034b8bc network manager: 1 idle, 2 asking to join, 3 in a session */
extern void GAME_text_draw(void);           /* 0x000c8350 (x,y,z,sx,sy,sz,size, str,0,r,g,b,1,0,0, alpha[stack]) */

#define NM_STATE   (GAME_net_session[0x20 / 4])     /* 0..5 as above */
#define NM_NET     (GAME_net_session[0x28 / 4])     /* the network this console is in: 1 = the lobby's */
#define NM_NETWANT (GAME_net_session[0x2c / 4])     /* the network it wants: 0 while an error or the way out closes it */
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
/* LSW2's own */
#define T_LOST       1509    /* Connection to network lost */
#define T_CONNECTING 1510    /* Connecting to host... (LSW2 has it but never shows it) */

static int nm_lost(void) { return NM_NET == 1 && NM_NETWANT == 1 && NM_ADHOC != 3; }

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

void lsw1_netmsg_notjoined_pre(u32 *regs) { nm_text(regs, T_NOT_JOINED); }  /* wrap 0x0010e374: error 4 */
void lsw1_netmsg_sleep_pre(u32 *regs)     { nm_text(regs, T_SLEEP); }       /* wrap 0x0010e3dc: error 5 */

/* wrap 0x0010e12c (state 2: jal 0x208f74, how many games were found): one line between the list and the title.
 * "Searching" only while the list has no game: then the search has shown its result.  The join lasts until the state is 4:
 * GAMENM_joining until the host accepts, then GAMENM_link 3 for the moment until its first message. */
static bh_args nm_a;
static bh_ret  nm_r;

void lsw1_netmsg_list_post(u32 *regs)
{
    u32 join = GAMENM_joining || GAMENM_link == 3, lost = nm_lost();
    u32 s = GAMEC_text_ptrs[lost ? T_LOST : join ? T_CONNECTING : T_SEARCHING];
    if (!s || (regs[2] && !join && !lost)) return;
    nm_a.f[0] = 0.0f; nm_a.f[1] = NM_LIST_Y(regs[2]); nm_a.f[2] = 1.0f;
    nm_a.f[3] = nm_a.f[4] = nm_a.f[5] = 0.6f; nm_a.f[6] = 1.7f;           /* size and width of the other states' text */
    nm_a.i[0] = s; nm_a.i[1] = 0; nm_a.i[2] = nm_a.i[3] = nm_a.i[4] = 0xff; nm_a.i[5] = 1; nm_a.i[6] = nm_a.i[7] = 0;
    nm_a.stk[0] = 0x80;
    bh_call((void *)GAME_text_draw, &nm_a, &nm_r);
}
