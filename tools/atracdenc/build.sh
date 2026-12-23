#!/bin/sh
# Build the atracdenc this project needs: upstream atracdenc 0.2.3 (LGPL, https://github.com/dcherednik/atracdenc)
# plus atracdenc-0.2.3-lsw.patch (AT3P_FRAMESZ, --container raw, plain WAV reader, the same frames in less time), compiled with the project's Zig.
#   sh tools/atracdenc/build.sh PATH/TO/atracdenc-0.2.3.tar.xz      (or the path of an extracted atracdenc-0.2.3 folder)
# Result: tools/atracdenc_build/build/atracdenc.exe (where full_build.py and pc_run_all.py look for it).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; TOOLS="$(dirname "$HERE")"
ZIG="${LSW2_ZIG:-$TOOLS/zig-x86_64-windows-0.17.1/zig.exe}"
[ -x "$ZIG" ] || { echo "zig not found: $ZIG (set LSW2_ZIG)"; exit 1; }
[ -n "$1" ] || { echo "usage: sh tools/atracdenc/build.sh atracdenc-0.2.3.tar.xz | extracted folder"; exit 1; }
B="$TOOLS/atracdenc_build"; rm -rf "$B"; mkdir -p "$B"
if [ -d "$1" ]; then cp -r "$1"/. "$B"/; else tar -xf "$1" -C "$B" --strip-components=1; fi
( cd "$B" && patch -p1 --binary < "$HERE/atracdenc-0.2.3-lsw.patch" )
cd "$B/src"
OUT=../build; mkdir -p $OUT/obj
T="-target x86_64-windows-gnu -O2"
INC="-I. -Ilib -Ilib/liboma/include -Ilib/fft/kissfft_impl -Iplatform/win/getopt -Ilib/libgha/include -Ilib/libgha"
DEF="-DPLATFORM_WINDOWS -D_CRT_SECURE_NO_WARNINGS -DLIBGHA_PLATFORM_WINDOWS -Dkiss_fft_scalar=float"
CXX="wav.cpp aea.cpp env.cpp transient_detector.cpp atrac1denc.cpp atrac/atrac1.cpp atrac/atrac1_dequantiser.cpp atrac/atrac_scale.cpp atrac/atrac_psy_common.cpp atrac/atrac1_bitalloc.cpp oma.cpp rm.cpp at3.cpp atrac3denc.cpp atrac/atrac3.cpp atrac/atrac3_bitstream.cpp atrac/at3p/at3p.cpp atrac/at3p/at3p_bitstream.cpp atrac/at3p/at3p_gha.cpp atrac/at3p/at3p_mdct.cpp atrac/at3p/at3p_tables.cpp lib/mdct/mdct.cpp lib/bs_encode/encode.cpp lib/bitstream/bitstream.cpp main.cpp help.cpp pcm_io_wavfile.cpp"
CC="atrac/atrac3plus_pqf/atrac3plus_pqf.c atrac/at3p/ff/atrac3plusdsp.c lib/fft/kissfft_impl/kiss_fft.c lib/fft/kissfft_impl/tools/kiss_fftr.c lib/libgha/src/gha.c lib/libgha/src/sle.c lib/liboma/src/liboma.c"
OBJS=""; for f in $CC $CXX; do OBJS="$OBJS $OUT/obj/$(echo $f | tr / _).o"; done
export ZIG OUT T INC DEF                          # one compiler per core
compile() { xargs -P "${NUMBER_OF_PROCESSORS:-4}" -I{} sh -c '"$ZIG" '"$1"' $T $INC $DEF -c "$1" -o "$OUT/obj/$(echo "$1" | tr / _).o"' _ {}; }
printf '%s\n' $CC | compile "cc -std=c11 -ffp-contract=off"
printf '%s\n' $CXX | compile "c++ -std=c++17"
"$ZIG" c++ $T $OBJS -o $OUT/atracdenc.exe
echo built "$B/build/atracdenc.exe"
