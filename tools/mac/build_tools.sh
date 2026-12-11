#!/bin/sh
# Build the two helper programs of the macOS Setup: atracdenc (our patched copy, LGPL) and vag2wav.
#   on the Mac:            sh tools/mac/build_tools.sh OUTDIR            (Xcode command line tools: xcode-select --install)
#   compile check anywhere: CC="zig cc -target aarch64-macos" CXX="zig c++ -target aarch64-macos" sh tools/mac/build_tools.sh OUTDIR
# Same sources, order and options as tools/atracdenc_build/build_zig.sh; -ffp-contract=off everywhere, because Apple Silicon would
# otherwise fuse multiply and add and the encoder's output would differ more from the Windows build than it has to.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$1"; OUT="$(cd "$1" && pwd)"; CC="${CC:-clang -mmacosx-version-min=12.0}"; CXX="${CXX:-clang++ -mmacosx-version-min=12.0}"
$CC -O2 -std=c99 "$HERE/vag2wav.c" -o "$OUT/vag2wav"
cd "$HERE/../atracdenc_build/src"; OBJ="$OUT/obj"; mkdir -p "$OBJ"
INC="-I. -Ilib -Ilib/liboma/include -Ilib/fft/kissfft_impl -Ilib/libgha/include -Ilib/libgha"
DEF="-Dkiss_fft_scalar=float"
CXXS="wav.cpp aea.cpp env.cpp transient_detector.cpp atrac1denc.cpp atrac/atrac1.cpp atrac/atrac1_dequantiser.cpp atrac/atrac_scale.cpp atrac/atrac_psy_common.cpp atrac/atrac1_bitalloc.cpp oma.cpp rm.cpp at3.cpp atrac3denc.cpp atrac/atrac3.cpp atrac/atrac3_bitstream.cpp atrac/at3p/at3p.cpp atrac/at3p/at3p_bitstream.cpp atrac/at3p/at3p_gha.cpp atrac/at3p/at3p_mdct.cpp atrac/at3p/at3p_tables.cpp lib/mdct/mdct.cpp lib/bs_encode/encode.cpp lib/bitstream/bitstream.cpp main.cpp help.cpp pcm_io_wavfile.cpp"
CS="atrac/atrac3plus_pqf/atrac3plus_pqf.c atrac/at3p/ff/atrac3plusdsp.c lib/fft/kissfft_impl/kiss_fft.c lib/fft/kissfft_impl/tools/kiss_fftr.c lib/libgha/src/gha.c lib/libgha/src/sle.c lib/liboma/src/liboma.c"
for f in $CS; do $CC -O2 -std=c11 -ffp-contract=off $INC $DEF -c $f -o "$OBJ/$(echo $f | tr / _).o"; done
for f in $CXXS; do $CXX -O2 -std=c++17 -ffp-contract=off $INC $DEF -c $f -o "$OBJ/$(echo $f | tr / _).o"; done
$CXX "$OBJ"/*.o -o "$OUT/atracdenc"; rm -rf "$OBJ"
echo "built $OUT/vag2wav and $OUT/atracdenc"
