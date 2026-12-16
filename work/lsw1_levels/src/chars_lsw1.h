/* chars_lsw1.h - workstream C: LSW1 characters (ids 242..), unlock routing and Dexter's shop. See notes/C.md.
 * Other workstreams call only what is declared here. */
#ifndef CHARS_LSW1_H
#define CHARS_LSW1_H

/* Character id of a table name (case-insensitive: "quigonjinn", "darthsidious", "Kaadu" ...), or -1.
 * Covers every entry (LSW2 0..239, Dexter 240, WA-7 241, LSW1 242..). Same-name LSW1 copies come after their LSW2
 * entry, so an LSW2 name always returns the LSW2 id (level files keep naming LSW2's entries). */
int lsw1_char_id(const char *name);

/* Story unlock of one character (A2: call it for every name of the manifest's level "unlocks" when an LSW1 level's
 * story is completed). E1 (the owner): the name/id resolves to the character's LSW1 OWN entry (ids >= 242: LSW1-only,
 * or the LSW1 copy of an LSW2-named character, generated map) and only lsw1_char_set_unlocked (LSW1 save block) is
 * written. LSW2's character bits +0x380/+0x3a0 and unlocked list are never touched. Returns 1 if newly unlocked. */
int lsw1_chars_story_unlock(int char_id);
int lsw1_chars_story_unlock_name(const char *name);

/* #92: the characters this results screen unlocked (lsw1_chars_story_unlock since the last lsw1_chars_new_clear), in order;
 * -1 past the end. The status screen's unlock page (5) flies each one to the grid; until its icon lands (0xff964 at the end of
 * its step) the grid shows it locked, as LSW1 and LSW2 do. */
int lsw1_chars_new(int k);
void lsw1_chars_new_clear(void);

/* Dexter's counter (Diner shop). lsw1_shop_enter() swaps the engine's grid for Dexter's LSW1 list (LSW1 prices),
 * lsw1_shop_leave() restores it; between the two the Cantina shop code builds/sells from the LSW1 list and the
 * "bought" state comes from the characters' unlock state, never from LSW2's shop bits. See notes/C.md (what is left:
 * the counter trigger that opens shop mode 0xe in area 59). */
void lsw1_shop_enter(void);
void lsw1_shop_leave(void);
extern int lsw1_shop_active;

#endif
