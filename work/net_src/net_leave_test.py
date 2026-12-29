"""net_leave_test.py: leaving the network, without an emulator. net_fix.c and lsw1_netmsg.c are compiled as they are for this computer; the game's
and the system's functions are a few lines here, with a clock that only moves when somebody sleeps.

1. every way out (Back on the list, Back on the error screen in and out of a game, Quit in a game): one network update per frame, so every frame
   gets its picture; what LSW2 does after its loop comes once, in its order, when the session is gone. Cross, circle and the cursor (the menu's
   update sees them) and START of the player who paused (0x1d8470 closes all menus then) change nothing meanwhile; a menu that was covered for some
   frames, or closed, does not go on by itself when it opens again
2. a join that fails while the player is leaving is given up at once, not after more tries
3. a silent server: HOME > Exit Game gets the network lock after 8 s, once, and the wrapper does not release it again
SRC= the root of another version of the repository."""
import os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.environ.get('SRC', os.path.join(HERE, '..', '..'))
C = r'''
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
#include "FILE"
static int bad; static void ok(int good, const char *what) { printf("%s %s\n", good ? "ok   " : "WRONG", what); bad += !good; }
static u32 clk = 1000; u32 GAME_net_time_ms(void) { return clk; } static char log_[65536]; static void say(const char *s) { strcat(log_, s); strcat(log_, " "); }
'''
FIX = C + r'''
u32 GAME_adhoc_state, GAME_net_session[1024]; volatile u32 GAME_adhoc_locked, GAME_net_lock = 7, GAME_frame_counter; volatile unsigned char GAME_sync_local; char GAME_net_lost_msg[4]; volatile int GAME_adhoc_handler;
void net_waiting(u32 ms) {} static int unlocks; void GAME_unlock(u32 l) { if (l == 7) unlocks++; }
void GAME_adhoc_change_state(u32 s) { if (s != 2 && GAME_adhoc_locked == 1) { GAME_adhoc_locked = 0; GAME_unlock(GAME_net_lock); } GAME_adhoc_state = s; }
u32 GAME_adhoc_disconnect(void) { GAME_adhoc_change_state(4); return 0; } void GAME_adhoc_poll(void) {} void GAME_net_set_error(void *s, const void *m, u32 c) {} void GAME_adhoc_event(int a, int b, void *c) {}
static u32 leave_at = ~0u, left_at; int GAME_sceKernelDelayThread(u32 us) { clk += us / 1000; if (clk >= leave_at && !S_LEAVING) { S_LEAVING = 1; left_at = clk; } return 0; }
void GAMEK_CreateThread(void) {} int GAMEK_StartThread(int a, u32 b, void *c) { return 0; } void GAMEK_CreateSema(void) {} int GAMEK_SignalSema(int a, int b) { return 0; } int GAMEK_priority(void) { return 0x20; } void GAMEK_devctl(void) {}
static jmp_buf out; static int waits; int GAMEK_WaitSema(int a, int b, u32 *t) { if (waits++) longjmp(out, 1); return 0; }
static int tries, scans; int GAMEK_ctl_init(int a, int b, const void *c) { return 0; } int GAMEK_ctl_connect(const void *g) { tries++; return -1; } int GAMEK_ctl_disconnect(void) { return -1; } int GAMEK_ctl_term(void) { return 0; }
int GAMEK_ctl_scan(void) { scans++; return -1; } int GAMEK_ctl_state(int *s) { *s = 0; return 0; } int GAMEK_ctl_scan_info(u32 *b, void *l) { *b = 0; return 0; } int GAMEK_ctl_add_handler(void (*f)(int, int, void *), void *a) { return 1; }
void bh_call(void *f, const bh_args *a, bh_ret *r) { r->v0 = 0; }
static u32 join_time(u32 leave_after, const char *group) { static char g[8]; memcpy(g, group, 8); memcpy(&GAME_net_session[0x6c / 4], "L1ARWSIM", 8); S_LEAVING = 0; ctl_put = 1; ctl_done = 0; ctl_q[0].op = OP_JOIN; waits = tries = scans = 0;
    leave_at = clk + leave_after; left_at = 0; { extern char *join_group; } ctl_test_group = g; if (!setjmp(out)) ctl_thread(0, 0); leave_at = ~0u; return clk - left_at; }
int main(void) {
    u32 t, n; char b[160];
    for (n = 0; n < 2; n++) for (t = 50; t < 1600; t += 150) { u32 d = join_time(t, n ? "L1ARWSIM" : "GAME0001"); if (!left_at) continue; sprintf(b, "%s: leaving %u ms after a join began that fails: over %u ms later", n ? "the lobby's group" : "a game's group", t, d); if (d > 510 || t < 1000 && d > 110) ok(0, b); else if (t < 400) ok(1, b); }
    S_LEAVING = 0; GAME_adhoc_state = 2; GAME_adhoc_locked = 1; ctl_on = 1; ctl_put = 5; ctl_done = 4; unlocks = 0; t = clk;      /* (the join is under way in the other thread) */
    while (clk - t < 40000 && !unlocks) { net_adhoc_poll(); clk += 16; }
    sprintf(b, "a silent server: the network lock is free after %u ms", clk - t); ok(unlocks == 1 && clk - t <= 10000, b);
    for (n = 0; n < 2000; n++) { net_adhoc_poll(); clk += 16; } GAME_adhoc_change_state(0); ok(unlocks == 1, "and is not released a second time when the join ends");
    return bad; }
'''
MSG = C + r'''
volatile u32 GAME_net_session[1024]; u32 GAMEC_text_ptrs[2000]; volatile u32 GAME_adhoc_state = 3; volatile u32 net_ctl_other; u32 GAMENM_manager; volatile u32 GAMENM_joining, GAMENM_asked, GAMENM_link;
volatile u32 GAMENM_frame, GAME_menu_depth_, GAMEL1R_cutscene, GAMENM_lobby_state = 9, GAMENM_paused, GAMENM_bfc8, GAME_hub_busy_a; volatile float GAMENM_title_fade; volatile int GAME_next_level = -1, GAMENM_next_level2 = -1; static unsigned char lev[0x200]; unsigned char *volatile GAME_level_ptr = lev;
int net_ppsspp(void) { return 1; } int GAME_adhoc_connect(const void *g) { return 0; } u32 GAME_adhoc_disconnect(void) { return 0; } void GAME_net_set_error(void *s, const char *m, u32 c) {} void GAMENM_open_socket(void *m) {} void GAME_text_draw(void) {}
void GAMENM_draw_begin(void) {} void GAMENM_section_begin(void) {} void GAMENM_hud_font(void) {} void GAMENM_hud_light(void) {} void GAMENM_section_clear(void) {} void GAMENM_section_end(void) {} void GAMENM_present(void) {} void bh_call(void *f, const bh_args *a, bh_ret *r) {}
static int updates, need, shutdowns; void GAMENM_net_update(void) { updates++; if (shutdowns && updates >= need) GAME_net_session[1] = 0; }
void GAMENM_shutdown(void) { if (!shutdowns++) say("shutdown"); GAME_net_session[2] = 1; GAME_net_session[0x3c / 4] = 0; if (GAME_net_session[9] != 5) GAME_net_session[9] = 0; }
void GAMENM_lobby_update(u32 *m) { say("lsw2"); } void GAMENM_lobby_close(void) { say("close"); } void GAME_sound(const char *n, int z) { say("sound"); } void GAMEPD_unpause(int v) { say("unpause"); } void GAMEPD_exit_to(int a) { say(a == 0xc2 ? "title" : "?"); } void GAMENM_open_error(void) {}
void GAMENM_quit_update(u32 *m) { if (m[26] && !m[13] && !GAME_net_session[1]) say("lsw2-quit"); else if (m[26] && !m[13]) say("LOOP"); else say("lsw2-other"); }
int GAME_sceKernelDelayThread(u32 us) { clk += us / 1000; return 0; }
volatile float GAMEI_fade; volatile u32 GAMENM_fade_a, GAMENM_fade_b, GAMENM_same_level; volatile s32 GAMEA2_prev_area_id; static int fades, crowds, clears;
void GAMENM_fade_start(void) { fades++; GAMEI_fade = -0.1f; GAMENM_fade_b = 1; } void GAME_menu_clear(void) { clears++; } void bh_crowd_frame(u32 *r) { crowds++; } void lsw1_hub_speeder_left(void) {}
static int menus; static void start_button(void) { if (lsw1_start_state() != 5) menus = 0; }      /* 0x1d8884..0x1d8894 */
static void way(const char *name, void (*f)(u32 *), int state, int coop, int paused, int btn, const char *want, int start) {
    u32 m[64], fr = 0, most = 0; char b[300]; menus = 1; GAMENM_frame += 50; memset((void *)GAME_net_session, 0, sizeof GAME_net_session); GAME_net_session[1] = 1; GAME_net_session[8] = GAME_net_session[9] = state; GAME_net_session[0x3c / 4] = coop; GAMENM_paused = paused; GAMENM_bfc8 = 1; GAMENM_title_fade = 1;
    updates = shutdowns = 0; need = 300; log_[0] = 0; *(u32 *)(lev + 0x120) = 0x1c;
    for (fr = 0; fr < 1000; fr++) { u32 u = updates; GAMENM_frame++; if (start && fr && fr % start == 0) start_button(); if (!menus) continue; memset(m, 0, sizeof m); if (fr == 0) m[btn] = 1; else if (fr % 7 == 3) { m[26] = fr & 1; m[27] = 1; m[13] = fr % 3; }   /* (buttons in between) */
        f(m); if (updates - u > most) most = updates - u; if (!GAME_net_session[1]) break; }
    sprintf(b, "%s%s: %u frames with a picture each, at most %u update a frame; then: %s", name, start ? ", START pressed" : "", fr + 1, most, log_); ok(fr + 1 == 300 && most == 1 && !strcmp(log_, want), b); }
int main(void) {
    u32 m[64] = { 0 };
    for (int st = 0; st < 3; st++) { int k = st == 1 ? 1 : st == 2 ? 13 : 0;
        way("Back on the list, from the pause menu", lsw1_lobby_update, 2, 0, 1, 27, "sound shutdown unpause close ", k); way("Back on the list", lsw1_lobby_update, 2, 0, 0, 27, "sound shutdown close ", k);
        way("Back on the error screen", lsw1_lobby_update, 5, 0, 1, 27, "sound shutdown close unpause ", k); way("Back on the error screen after a game", lsw1_lobby_update, 5, 1, 1, 27, "sound shutdown close title ", k);
        way("Quit in a game with another player", lsw1_quit_update, 3, 1, 0, 26, "shutdown lsw2-quit ", k); way("... on the other console", lsw1_quit_update, 4, 1, 0, 26, "shutdown lsw2-quit ", k); }
    for (int quit = 0; quit < 2; quit++) { int i; void (*f)(u32 *) = quit ? lsw1_quit_update : lsw1_lobby_update;                       /* the menu closed or covered in the middle of it */
        memset((void *)GAME_net_session, 0, sizeof GAME_net_session); GAME_net_session[1] = 1; GAME_net_session[8] = GAME_net_session[9] = quit ? 3 : 2; *(u32 *)(lev + 0x120) = 0x1c; updates = shutdowns = 0; need = 300; GAMENM_frame += 50;
        for (i = 0; i < 40; i++) { memset(m, 0, sizeof m); if (!i) m[quit ? 26 : 27] = 1; GAMENM_frame++; f(m); }
        GAMENM_frame += 30; log_[0] = 0; for (i = 0; i < 400; i++) { memset(m, 0, sizeof m); GAMENM_frame++; if (i > 200) GAME_net_session[1] = 0; f(m); }
        ok(!strstr(log_, "lsw2-quit") && !strstr(log_, "close"), quit ? "Quit interrupted by another menu: the next quit confirm waits for its own answer" : "Back on the list interrupted: the next list is an ordinary one"); }
    for (int quit = 0; quit < 2; quit++) for (int gap = 1; gap < 40; gap += 38) { int i; void (*f[2])(u32 *) = { lsw1_lobby_update, lsw1_quit_update };      /* ... and the other kind of menu opens: START works there */
        memset((void *)GAME_net_session, 0, sizeof GAME_net_session); GAME_net_session[1] = 1; GAME_net_session[8] = GAME_net_session[9] = quit ? 3 : 2; *(u32 *)(lev + 0x120) = 0x1c; updates = shutdowns = 0; need = 300; GAMENM_frame += 50;
        for (i = 0; i < 20; i++) { memset(m, 0, sizeof m); if (!i) m[quit ? 26 : 27] = 1; GAMENM_frame++; f[quit](m); }
        menus = 1; start_button(); i = menus; GAMENM_frame += gap; for (int j = 0; j < 3; j++) { memset(m, 0, sizeof m); GAMENM_frame++; f[!quit](m); } start_button();
        sprintf(log_, "%s interrupted, %d frames later the other menu: START closes it", quit ? "Quit" : "Back on the list", gap); ok(i && !menus, log_); log_[0] = 0; }
    for (int from = 0; from < 2; from++) { float f1, f2; int from1, from2;       /* a join from the Diner (59) and from the Cantina (176), then an ordinary change */
        memset((void *)GAME_net_session, 0, sizeof GAME_net_session); GAMENM_frame += 50; memset(m, 0, sizeof m); lsw1_lobby_update(m); fades = crowds = clears = 0;
        GAME_net_session[0x3c / 4] = 1; lsw1_fade_start(); f1 = GAMEI_fade; GAMEA2_prev_area_id = from ? 176 : 59; GAMENM_same_level = from; lsw1_level_from(); from1 = GAMEA2_prev_area_id == 176 && GAMENM_same_level == 1 && GAMENM_fade_b == 0;
        lsw1_fade_start(); f2 = GAMEI_fade; GAMEA2_prev_area_id = 59; GAMENM_same_level = 0; lsw1_level_from(); from2 = GAMEA2_prev_area_id == 59 && !GAMENM_same_level;
        ok(f1 == 1.0f && from1 && crowds == 1 && f2 < 0 && from2 && fades == 2 && clears == 2, from ? "a join from the Cantina: black at once, from the Cantina; the next change as ever" : "a join from the Diner: black at once, from the Cantina; the next change as ever");
        GAME_net_session[0x3c / 4] = 0; lsw1_fade_start(); GAMEA2_prev_area_id = 59; lsw1_level_from(); ok(GAMEI_fade < 0 && GAMEA2_prev_area_id == 59 && crowds == 1, "alone: LSW2's own fade"); }
    menus = 1; GAMENM_frame += 50; start_button(); ok(!menus, "START closes the pause menu as ever when nobody is leaving");
    memset(m, 0, sizeof m);
    GAME_net_session[1] = 0; log_[0] = 0; m[26] = 1; lsw1_quit_update(m); ok(!strcmp(log_, "lsw2-quit "), "Quit alone is LSW2's own"); GAME_net_session[1] = 1; *(u32 *)(lev + 0x120) = 3; log_[0] = 0; shutdowns = 0; lsw1_quit_update(m); ok(!shutdowns, "Quit from a level to the hub leaves the session open");
    GAME_net_session[8] = GAME_net_session[9] = 1; log_[0] = 0; m[26] = 0; m[27] = 1; lsw1_lobby_update(m); ok(!strcmp(log_, "lsw2 "), "Back while hosting is LSW2's own");
    return bad; }
'''


def main():
    cc = [os.environ['CC']] if os.environ.get('CC') else [shutil.which('cc')] if shutil.which('cc') else [shutil.which('zig'), 'cc']; bad = 0
    with tempfile.TemporaryDirectory() as d:
        fix = open(os.path.join(ROOT, 'work', 'net_src', 'net_fix.c')).read().replace('(const char *)ctl_q[k].a', 'ctl_test_group')     # (a pointer does not fit into the request here)
        open(os.path.join(d, 'fix.c'), 'w').write('static const char *ctl_test_group;\n' + fix); msg = open(os.path.join(ROOT, 'work', 'lsw1_levels', 'src', 'lsw1_netmsg.c')).read().replace('GAME_menu_depth', 'GAME_menu_depth_')
        open(os.path.join(d, 'msg.c'), 'w').write(msg + ('' if 'lsw1_start_state' in msg else '\nu32 lsw1_start_state(void) { return NM_STATE; }\n'))      # (an older version: LSW2's own)
        for name, src in (('fix', FIX), ('msg', MSG)):
            c, x = os.path.join(d, 't_%s.c' % name), os.path.join(d, name); open(c, 'w').write(src.replace('FILE', name + '.c').replace('{ extern char *join_group; } ', ''))
            subprocess.run([*cc, '-O1', '-w', '-I', os.path.join(HERE, '..', '..', 'tools', 'rt'), '-I', os.path.join(HERE, '..', 'bh_src'), '-I', d, '-o', x, c], check=True); bad += subprocess.run([x], timeout=60).returncode != 0
    print('RESULT:', 'FAIL' if bad else 'PASS'); return bad


if __name__ == '__main__': sys.exit(main())
