#!/bin/sh
# Build the LSW2-modding atracdenc (upstream 0.2.3 + AT3P_FRAMESZ + --container raw + plain WAV reader) with Zig.
set -e
cd "$(dirname "$0")/src"
ZIG="$(cd ../../zig-x86_64-windows-0.17.1 && pwd)/zig.exe"
OUT=../build; mkdir -p $OUT/obj
T="-target x86_64-windows-gnu -O2"
INC="-I. -Ilib -Ilib/liboma/include -Ilib/fft/kissfft_impl -Iplatform/win/getopt -Ilib/libgha/include -Ilib/libgha"
DEF="-DPLATFORM_WINDOWS -D_CRT_SECURE_NO_WARNINGS -DLIBGHA_PLATFORM_WINDOWS -Dkiss_fft_scalar=float"
CXX="wav.cpp aea.cpp env.cpp transient_detector.cpp atrac1denc.cpp atrac/atrac1.cpp atrac/atrac1_dequantiser.cpp atrac/atrac_scale.cpp atrac/atrac_psy_common.cpp atrac/atrac1_bitalloc.cpp oma.cpp rm.cpp at3.cpp atrac3denc.cpp atrac/atrac3.cpp atrac/atrac3_bitstream.cpp atrac/at3p/at3p.cpp atrac/at3p/at3p_bitstream.cpp atrac/at3p/at3p_gha.cpp atrac/at3p/at3p_mdct.cpp atrac/at3p/at3p_tables.cpp lib/mdct/mdct.cpp lib/bs_encode/encode.cpp lib/bitstream/bitstream.cpp main.cpp help.cpp pcm_io_wavfile.cpp"
CC="atrac/atrac3plus_pqf/atrac3plus_pqf.c atrac/at3p/ff/atrac3plusdsp.c lib/fft/kissfft_impl/kiss_fft.c lib/fft/kissfft_impl/tools/kiss_fftr.c lib/libgha/src/gha.c lib/libgha/src/sle.c lib/liboma/src/liboma.c"
OBJS=""
for f in $CC; do o=$OUT/obj/$(echo $f | tr / _).o; "$ZIG" cc $T -std=c11 -ffp-contract=off $INC $DEF -c $f -o $o; OBJS="$OBJS $o"; done
for f in $CXX; do o=$OUT/obj/$(echo $f | tr / _).o; "$ZIG" c++ $T -std=c++17 $INC $DEF -c $f -o $o; OBJS="$OBJS $o"; done
"$ZIG" c++ $T $OBJS -o $OUT/atracdenc.exe
echo built $OUT/atracdenc.exe
