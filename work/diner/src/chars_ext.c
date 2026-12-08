/* Per-character static arrays of LSW2 that are fixed at 240 entries (seg1 .bss), re-homed in the blob with room for
 * the appended characters. build_diner.sh retargets every relocated reference to them (inject.py --move).
 * The 0x11c-byte state array (seg1 0x115f78) is NOT moved: entries 240/241 use the old space of chars_ext_models'
 * original (seg1 0x1269b8, right after it), which nothing references any more. All .bss (zero at start). */
#include "chars_ext.h"
void *chars_ext_models[CHARS_EXT_COUNT] __attribute__((aligned(16)));    /* was seg1 0x1269b8 */
void *chars_ext_ptrs[CHARS_EXT_COUNT] __attribute__((aligned(16)));      /* was seg1 0x1430c8 */
_Static_assert(CHARS_EXT_COUNT * 0x11c <= 0x10a40 + 0x3c0, "state array no longer fits in place");
