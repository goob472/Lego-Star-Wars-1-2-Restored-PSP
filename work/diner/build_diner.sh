#!/bin/sh
# Build BH + net + Diner free-roam (FR) blob into a separate output folder. Run from the project root:
#   sh work/diner/build_diner.sh            (release)
#   BH_EXTRA_CFLAGS=-DBH_DEBUG sh work/diner/build_diner.sh   (debug: SI6 owns the crawl hook)
# Does not modify build_bh.sh; output defaults to work/inject/out_diner.
set -e
cd "$(dirname "$0")/../.."
SRC=work/bh_src
FR=work/diner/src
ARGS=""
addhooks() { while read -r kind addr sym rest; do
  case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
done < "$1"; }
addhooks $SRC/hooks_all.txt
addhooks work/net_src/hooks_net.txt
addhooks work/net_src/hooks_delay.txt
addhooks $FR/hooks_fr.txt
case "$BH_EXTRA_CFLAGS" in
  *BH_DEBUG*) addhooks $SRC/hooks_debug.txt;;
  *)          addhooks $FR/hooks_fr_release.txt;;
esac
OUT=${DINER_OUT:-work/inject/out_diner}
mkdir -p $OUT
cat $SRC/game_syms_all.txt $FR/game_syms_fr.txt > $OUT/game_syms_diner.txt
# Expanded character table: LSW2's 240 entries + Dexter (240) + WA-7 (241); see work/diner/CHARS.md
# NO_CHARS=1: build without the character-table expansion (bisect test): no table, no --move, no count patch
if [ -n "$NO_CHARS" ]; then CHARSRC=""; else
python work/diner/tools/gen_chars_ext.py work/inject/in/BOOT.BIN $OUT/chars_ext_table.c work/diner/build/diner/chars.json
CHARSRC="--src $FR/chars_ext.c --src $OUT/chars_ext_table.c"; fi
# The 0x11c-byte state array (seg1 0x115f78) stays in place: it grows into the old model-pointer array right after
# it (seg1 0x1269b8, 0x3c0 bytes >= 2 x 0x11c), which moves to the blob with every reference retargeted.
CHARS="--move 0x245414:0x4380=chars_ext_table --move 0x381230:0x3c0=chars_ext_models --move 0x39d940:0x3c0=chars_ext_ptrs"
[ -n "$NO_CHARS" ] && CHARS=""
python tools/inject.py --in work/inject/in/BOOT.BIN \
  --src $SRC/bh_core.c --src $SRC/bh_coexist.c --src $SRC/bh_flow.c --src $SRC/bh_winlose.c \
  --src $SRC/bh_gates.c --src $SRC/bh_hud.c --src $SRC/bh_chars.c --src $SRC/bh_menu.c --src $SRC/bh_sitters.c --src $SRC/bh_crowd.c --src $SRC/bh_power.c --src $SRC/bh_power_stubs.S --src $SRC/bh_audiofix.c --src $SRC/bh_skipintro.c --src work/net_src/net_fix.c --src work/net_src/net_delay.c \
  --src $FR/fr_mode.c $CHARSRC \
  -I $SRC -I $FR --syms $OUT/game_syms_diner.txt $ARGS $CHARS --out $OUT
python tools/apply_msfix.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python tools/apply_power.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_patch.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_delay.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
[ -n "$NO_CHARS" ] || python work/diner/tools/char_count_patch.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
