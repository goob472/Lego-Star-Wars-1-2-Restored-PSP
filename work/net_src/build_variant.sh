#!/bin/sh
# Variant builds of the current BH release + network fixes.  Run from the project root.
#   DELAY=2   add the optional input delay (net_delay.c, D frames)      LAGSIM=1  add the TEST-ONLY latency simulator
#   OUT=work/inject/out_bh_delay  sh work/net_src/build_variant.sh
set -e
cd "$(dirname "$0")/../.."
SRC=work/bh_src; NET=work/net_src; OUT=${OUT:-work/inject/out_bh_variant}
mkdir -p $OUT
cp $SRC/game_syms_all.txt $OUT/syms.txt
HOOKS="$SRC/hooks_all.txt $NET/hooks_net.txt $NET/hooks_delay.txt $NET/hooks_smooth.txt"; EXTRA=""; CF=""   # input delay is part of build_bh.sh now
if [ -n "$DELAY" ]; then CF="$CF -DNET_INPUT_DELAY=$DELAY"; fi
if [ -n "$LAGSIM" ]; then echo "GAME_sceNetAdhocPdpSend  0x00218488" >> $OUT/syms.txt; EXTRA="$EXTRA --src $NET/net_lagsim.c"; CF="$CF -DNET_LAGSIM"; fi
ARGS=""
for f in $HOOKS; do
  while read -r kind addr sym rest; do
    case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
  done < $f
done
[ -n "$LAGSIM" ] && ARGS="$ARGS --wrap 0x00055658=lagsim_send_pre,-"
SRCS=$(grep -o -- '--src [^ ]*' $SRC/build_bh.sh | sed "s#\$SRC#$SRC#" | tr '\n' ' ')
BH_EXTRA_CFLAGS="$CF" python tools/inject.py --in work/inject/in/BOOT.BIN $SRCS $EXTRA -I $SRC --syms $OUT/syms.txt $ARGS --out $OUT
python tools/apply_msfix.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python tools/apply_power.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python $NET/net_patch.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python $NET/net_delay.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
true
