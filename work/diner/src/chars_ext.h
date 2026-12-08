/* Expanded character table for the Diner build: LSW2's 240 entries + Dexter (240) + WA-7 (241). */
#ifndef CHARS_EXT_H
#define CHARS_EXT_H
#define CHARS_LSW2_COUNT 240
#define CHARS_EXT_COUNT  242
struct char_entry {               /* BOOT 0x245414 layout, 0x48 bytes: w[0] text id, w[2] folder*, w[3] name*,
                                     w[5]/w[6] class callbacks, w[8] state-array entry* (set at init) */
    void *w[18];
};
#endif
