/* lsw1_cmds2.h - the remaining LSW1 AI-script commands (lsw1_cmds2.c; spec work/lsw1_areacode/port_cmds_puzzles.md).
 * lsw1_cmds.c appends these to its extended tables and calls l1cmd2_frame() from l1cmd_frame(). */
#ifndef LSW1_CMDS2_H
#define LSW1_CMDS2_H
/* same layouts as the PSP tables 0x255694 {name, eval, resolve} / 0x255cf4 {name, fn} (lsw1_cmds.c l2_cond / l2_act) */
typedef struct { const char *name; void *eval; void *resolve; } l1c2_cond;
typedef struct { const char *name; void *fn; } l1c2_act;
int l1cmd2_add_conds(void *tab, int n, int max);   /* appends; returns the new count (no terminator written) */
int l1cmd2_add_acts(void *tab, int n, int max);
void l1cmd2_frame(void);                           /* per frame, after the door triggers */
/* Kashyyyk_D boulders (LSW1 DAT_0054a6f0[3]: objects with the position at +0x30). LSW1's area code (0x24c530) spawns
 * them; until that is ported they stay 0 and BoulderSection only follows the player (see the report). */
extern unsigned char *volatile l1_kd_boulder[3];
#endif
