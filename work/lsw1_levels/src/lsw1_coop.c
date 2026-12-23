/* lsw1_coop.c - workstream E2: co-op (ad-hoc lockstep) sync of the LSW1 save block (review_D2 #3).
 *
 * Stock join sync (multiplayer menu update 0x10dca0, mode 0xa, runs on BOTH consoles once session+0x3c says the
 * host's published SAVE arrived): 0x10de8c bulk transfer 0x209144(SAVE, 0x408, 0) -> 0x208264, then
 * 0x10dee8 0x209144(0x381f60, 0x210, 0). 0x208264(session, buf, size, flag): both sides store buf/size
 * (gp-0x4f74/-0x4f70) and pass two frame-sync barriers (0x208034) BEFORE any data moves; with flag 0 the host
 * (session state 1/3) sends 0xac-byte chunks (0x207ea4) and waits for each ack, the client (state 2/4) waits for
 * each chunk (dispatcher 0x2088d0 -> 0x2079d4 copies min(0xac, size-off) into buf) and acks it (0x208120). The
 * messages are the network manager's reliable ones (resend 100 ms with net_patch N2), so latency only stretches
 * the transfer: no chunk is dropped, and the wait has no game-side cap (it ends only on a session error).
 * (The boot-time publish 0xf4164 -> 0x208fac(SAVE, 0x408) and its message types 2..7 are fixed at 6 x 0xac bytes
 * and cannot carry more; they are left alone.)
 *
 * E1 jal 0x0010de8c (was jal 0x209144, delay slot `or a2,zero,zero` stays): after the stock 0x408 transfer both
 *    consoles pack their LSW1 block (the save-tail image, LSW1_BLOCK_IMAGE bytes with magic and checksum) and run
 *    a second transfer of it with the same call and the same flag, so it is paired and barrier-synced exactly like
 *    the stock one. The host keeps its own image; the client receives the host's. Both then apply the buffer: on
 *    the host that rewrites the same values, on the client it replaces the block (same semantics as SAVE itself:
 *    the client plays on the host's progress). An image that fails the check (session error mid-transfer) is not
 *    applied. Plain jal shim (no register-file trampoline): integer arguments only, no FPU use.
 * E2 hook 0x00206ac0 (session set-up 0x2069b8, right after strcpy(session+0x6c, "STARWARS") at 0x206ab8, which
 *    net_delay.c's net_lobby_name turns into "STARWNTn" (n = 0 Off or A Auto, the input-delay setting); displaced
 *    `sb zero,0x74(s0) ; or a0,s0,zero`): the ad-hoc group name gets "L1" for "ST" ("L1ARWNTn"), so
 *    this build only meets this build. A build without the second transfer (vanilla, BH/Diner release) would stop
 *    at the extra barrier pair (both sides hit the N6 20 s "connection lost"), or with a later barrier receive
 *    chunks into its stale bulk buffer; separate lobbies avoid both. The delay setting still separates lobbies.
 * Runs at the join only; nothing per frame. */
#include "bh.h"
#include "lsw1_save.h"

extern u8 GAMEA2_save[];                                  /* 0x0036e880 LSW2 SAVE (0x408) */
extern u32 GAMEE2_net_bulk(void *buf, u32 size, u32 flag);  /* 0x00209144 -> 0x208264(session, buf, size, flag) */

void net_opt_transfer(int done);                         /* work/net_src/net_delay.c */

#define R_S0 16
__attribute__((aligned(16))) static u8 lsw1_coop_image[LSW1_BLOCK_IMAGE];
int lsw1_coop_synced;            /* 1 = the last join applied a valid LSW1 image (debug/info) */

u32 lsw1_coop_bulk(void *buf, u32 size, u32 flag)
{
    u32 r, save = buf == (void *)GAMEA2_save && size == 0x408;
    if (save) net_opt_transfer(0);               /* the input-delay byte as every build reads it */
    r = GAMEE2_net_bulk(buf, size, flag);
    if (!save) return r;
    net_opt_transfer(1);
    lsw1_block_pack(lsw1_coop_image);
    GAMEE2_net_bulk(lsw1_coop_image, LSW1_BLOCK_IMAGE, flag);
    lsw1_coop_synced = lsw1_block_apply(lsw1_coop_image, LSW1_BLOCK_IMAGE);
    return r;
}

void lsw1_lobby_hook(u32 *regs)
{
    char *g = (char *)regs[R_S0] + 0x6c;     /* 8-char ad-hoc group name, terminated at +0x74 by the displaced sb */
    if (g[0] == 'S' && g[1] == 'T') { g[0] = 'L'; g[1] = '1'; }
}
