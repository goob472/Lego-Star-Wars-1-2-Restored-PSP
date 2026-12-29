#!/bin/sh
# Build BH + net + Diner route (work/diner, read-only here) + LSW1 levels blob. Run from the project root:
#   sh work/lsw1_levels/build_lsw1.sh             (release)
#   BH_EXTRA_CFLAGS=-DBH_DEBUG sh work/lsw1_levels/build_lsw1.sh
# Output: work/inject/out_lsw1 (LSW1_OUT= to change). Never writes work/diner or output/.
# Plug-in points (each workstream adds files, nobody edits this script for a new piece):
#   src/*.c src/*.S          compiled into the blob
#   src/hooks_*.txt          hook/jal/wrap/word/replace lines (same format as work/bh_src/hooks_all.txt)
#   src/game_syms_*.txt      extra game symbols
#   src/moves_*.txt          lines "ADDR:SIZE=SYM" passed as --move
#   src/syms_drop.txt        names removed from the concatenated syms (they are defined in the blob instead)
#   tools/gen_*.py           generators run first: python tools/gen_X.py <BOOT.BIN> <OUT>  (write C into OUT/gen)
#   tools/post_*.py          post patches run last, in name order: python tools/post_X.py <BOOT.BIN> <EBOOT.BIN>
set -e
cd "$(dirname "$0")/../.."
SRC=work/bh_src
FR=work/diner/src
L1=work/lsw1_levels
ARGS=""
addhooks() { while read -r kind addr sym rest; do
  case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
done < "$1"; }
addhooks $SRC/hooks_all.txt
addhooks work/net_src/hooks_net.txt
addhooks work/net_src/hooks_delay.txt
addhooks work/net_src/hooks_stream.txt   # co-op input stream (net_stream.c)
addhooks $FR/hooks_fr.txt
case "$BH_EXTRA_CFLAGS" in
  *BH_DEBUG*) addhooks $SRC/hooks_debug.txt;;
  *)          addhooks $FR/hooks_fr_release.txt;;
esac
for f in $L1/src/hooks_*.txt; do [ -f "$f" ] && addhooks "$f"; done
OUT=${LSW1_OUT:-work/inject/out_lsw1}
mkdir -p $OUT/gen; rm -f "$OUT"/gen/*.c      # all of them are written again below; one whose generator is gone must not stay
cat $SRC/game_syms_all.txt $FR/game_syms_fr.txt work/net_src/game_syms_stream.txt > $OUT/game_syms_all.txt
for f in $L1/src/game_syms_*.txt; do [ -f "$f" ] && cat "$f" >> $OUT/game_syms_all.txt; done
if [ -f $L1/src/syms_drop.txt ]; then
  grep -v -E "^($(grep -v '^#' $L1/src/syms_drop.txt | awk 'NF{print $1}' | paste -sd'|' -))[[:space:]]" $OUT/game_syms_all.txt > $OUT/game_syms_lsw1.txt
else cp $OUT/game_syms_all.txt $OUT/game_syms_lsw1.txt; fi
for g in $L1/tools/gen_*.py; do [ -f "$g" ] && python $g work/inject/in/BOOT.BIN $OUT; done
# NET_LAGSIM=1: TEST-ONLY network delay/loss simulator (work/net_src/net_lagsim.c); never in a release
LAGSRC=""; LAGCF=""
if [ -n "$NET_LAGSIM" ]; then
  echo "GAME_sceNetAdhocPdpSend  0x00218488" >> $OUT/game_syms_lsw1.txt
  LAGSRC="--src work/net_src/net_lagsim.c"; LAGCF=" -DNET_LAGSIM"; ARGS="$ARGS --wrap 0x00055658=lagsim_send_pre,-"
fi
# NET_TRACE=1: TEST-ONLY record of every co-op frame's timing (work/net_src/net_trace.c, read by net_bench.py)
if [ -n "$NET_TRACE" ]; then
  cat work/net_src/game_syms_trace.txt >> $OUT/game_syms_lsw1.txt
  LAGSRC="$LAGSRC --src work/net_src/net_trace.c"; LAGCF="$LAGCF -DNET_TRACE"
fi
MOVES=""
for f in $L1/src/moves_*.txt; do [ -f "$f" ] && for m in $(grep -v '^#' "$f" | awk 'NF{print $1}'); do MOVES="$MOVES --move $m"; done; done
CSRC=""
for c in $L1/src/*.c $L1/src/*.S $OUT/gen/*.c; do [ -f "$c" ] && CSRC="$CSRC --src $c"; done
COOP_ID=${COOP_ID:-$(python work/net_src/coop_id.py)}   # the co-op lobby of this version (net_delay.c net_lobby_name)
BH_EXTRA_CFLAGS="$BH_EXTRA_CFLAGS -DNET_STREAM$LAGCF -DCOOP_ID=\"$COOP_ID\"" python tools/inject.py --in work/inject/in/BOOT.BIN \
  --src $SRC/bh_core.c --src $SRC/bh_coexist.c --src $SRC/bh_flow.c --src $SRC/bh_winlose.c \
  --src $SRC/bh_gates.c --src $SRC/bh_hud.c --src $SRC/bh_chars.c --src $SRC/bh_menu.c --src $SRC/bh_sitters.c --src $SRC/bh_crowd.c --src $SRC/bh_power.c --src $SRC/bh_power_stubs.S --src $SRC/bh_audiofix.c --src $SRC/bh_skipintro.c --src work/net_src/net_fix.c --src work/net_src/net_delay.c --src work/net_src/net_stream.c $LAGSRC \
  --src $FR/fr_mode.c $CSRC \
  -I $SRC -I $FR -I $L1/src -I $OUT/gen --syms $OUT/game_syms_lsw1.txt $ARGS $MOVES --out $OUT
python tools/apply_msfix.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python tools/apply_power.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_patch.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_delay.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_stream.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
for p in $L1/tools/post_*.py; do [ -f "$p" ] && python $p $OUT/BOOT.BIN $OUT/EBOOT.BIN; done
echo "LSW1 build OK -> $OUT/EBOOT.BIN"
