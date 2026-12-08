/* lsw1_cmds.h - LSW1 door triggers (doortrigger_start blocks, generated table) for lsw1_cmds.c */
#ifndef LSW1_CMDS_H
#define LSW1_CMDS_H
#define DT_MAXPAD 12
typedef struct { s32 area; s8 fp_count; u8 no_finish, npads, nforce;
                 const char *door; const char *pad[DT_MAXPAD]; const char *force[2]; } l1_dt_def;
extern const l1_dt_def l1_dt_defs[];
extern const int l1_dt_ndefs;
void l1cmd_frame(void);
#endif
