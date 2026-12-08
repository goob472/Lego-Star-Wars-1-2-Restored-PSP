#!/bin/sh
# Build the BH blob. Run from the project root:  sh work/bh_src/build_bh.sh
set -e
cd "$(dirname "$0")/../.."
SRC=work/bh_src
ARGS=""
while read -r kind addr sym rest; do
  case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
done < $SRC/hooks_all.txt
while read -r kind addr sym rest; do   # ad-hoc network fixes (work/net_src)
  case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
done < work/net_src/hooks_net.txt
while read -r kind addr sym rest; do   # optional co-op input delay (work/net_src/net_delay.c, Options menu)
  case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
done < work/net_src/hooks_delay.txt
while read -r kind addr sym rest; do   # co-op smoothing (work/net_src/net_smooth.c)
  case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
done < work/net_src/hooks_smooth.txt
case "$BH_EXTRA_CFLAGS" in *BH_DEBUG*)   # test builds only: skip-intro etc.
  while read -r kind addr sym rest; do
    case "$kind" in hook|jal|wrap|word|replace) ARGS="$ARGS --$kind $addr=$sym";; esac
  done < $SRC/hooks_debug.txt;;
esac
OUT=${BH_OUT:-work/inject/out_bh}   # BH_OUT=work/inject/out_bh_icon ; BH_EXTRA_CFLAGS="-DFOO" is passed to zig cc
mkdir -p $OUT
python tools/inject.py --in work/inject/in/BOOT.BIN \
  --src $SRC/bh_core.c --src $SRC/bh_coexist.c --src $SRC/bh_flow.c --src $SRC/bh_winlose.c \
  --src $SRC/bh_gates.c --src $SRC/bh_hud.c --src $SRC/bh_chars.c --src $SRC/bh_menu.c --src $SRC/bh_sitters.c --src $SRC/bh_crowd.c --src $SRC/bh_power.c --src $SRC/bh_power_stubs.S --src $SRC/bh_audiofix.c --src $SRC/bh_skipintro.c --src work/net_src/net_fix.c --src work/net_src/net_delay.c --src work/net_src/net_smooth.c \
  -I $SRC --syms $SRC/game_syms_all.txt $ARGS --out $OUT
python tools/apply_msfix.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python tools/apply_power.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_patch.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
python work/net_src/net_delay.py $OUT/BOOT.BIN $OUT/EBOOT.BIN
