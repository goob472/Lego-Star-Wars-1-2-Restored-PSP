#!/bin/sh
# Build the helper programs of the macOS Setup: atracdenc (our patched copy, LGPL), vag2wav and, on a Mac, a small FFmpeg (LGPL).
#   on the Mac:            sh tools/mac/build_tools.sh OUTDIR            (Xcode command line tools: xcode-select --install)
#   compile check anywhere: CC="zig cc -target aarch64-macos" CXX="zig c++ -target aarch64-macos" sh tools/mac/build_tools.sh OUTDIR
# Same sources, order and options as tools/atracdenc_build/build_zig.sh; -ffp-contract=off everywhere (Apple Silicon would otherwise
# fuse multiply and add) and detmath.h, so that the encoder's output is the same as the Windows build's to the last bit.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; mkdir -p "$1"; OUT="$(cd "$1" && pwd)"; CC="${CC:-clang -mmacosx-version-min=12.0}"; CXX="${CXX:-clang++ -mmacosx-version-min=12.0}"
$CC -O2 -std=c99 "$HERE/vag2wav.c" -o "$OUT/vag2wav"
cd "$HERE/../atracdenc_build/src"; OBJ="$OUT/obj"; mkdir -p "$OBJ"
INC="-I. -Ilib -Ilib/liboma/include -Ilib/fft/kissfft_impl -Ilib/libgha/include -Ilib/libgha"
DEF="-Dkiss_fft_scalar=float"
CXXS="wav.cpp aea.cpp env.cpp transient_detector.cpp atrac1denc.cpp atrac/atrac1.cpp atrac/atrac1_dequantiser.cpp atrac/atrac_scale.cpp atrac/atrac_psy_common.cpp atrac/atrac1_bitalloc.cpp oma.cpp rm.cpp at3.cpp atrac3denc.cpp atrac/atrac3.cpp atrac/atrac3_bitstream.cpp atrac/at3p/at3p.cpp atrac/at3p/at3p_bitstream.cpp atrac/at3p/at3p_gha.cpp atrac/at3p/at3p_mdct.cpp atrac/at3p/at3p_tables.cpp lib/mdct/mdct.cpp lib/bs_encode/encode.cpp lib/bitstream/bitstream.cpp main.cpp help.cpp pcm_io_wavfile.cpp"
CS="atrac/atrac3plus_pqf/atrac3plus_pqf.c atrac/at3p/ff/atrac3plusdsp.c lib/fft/kissfft_impl/kiss_fft.c lib/fft/kissfft_impl/tools/kiss_fftr.c lib/libgha/src/gha.c lib/libgha/src/sle.c lib/liboma/src/liboma.c lib/detmath/detmath.c"
export CC CXX INC DEF OBJ                         # one compiler per core
compile() { xargs -P "$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)" -I{} sh -c '$'"$1"' -O2 -ffp-contract=off -include lib/detmath/detmath.h $INC $DEF -c "$1" -o "$OBJ/$(echo "$1" | tr / _).o"' _ {}; }
printf '%s\n' $CS | compile "CC -std=c11"
printf '%s\n' $CXXS | compile "CXX -std=c++17"
$CXX "$OBJ"/*.o -o "$OUT/atracdenc"; rm -rf "$OBJ"
echo "built $OUT/vag2wav and $OUT/atracdenc"
[ "$(uname -s)" = Darwin ] || exit 0

# FFmpeg, unmodified and only what the XMB background and the start movie need (LSW1-PSP/tools/xmb_art.py, pmf.py: the
# pictures of LSW1's MPEG-2 intro movie as PNGs; mpegvideo is how FFmpeg recognises the movie's video stream). No GPL or nonfree parts, no libraries outside macOS itself.
FV=9.1; FSHA=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
FURL="https://ffmpeg.org/releases/ffmpeg-$FV.tar.xz"
FCONF="--disable-everything --disable-autodetect --disable-doc --disable-debug --disable-network --disable-programs --enable-ffmpeg --enable-zlib --enable-protocol=file,pipe --enable-demuxer=mpegps,mpegvideo --enable-parser=mpegvideo --enable-decoder=mpeg2video --enable-filter=scale --enable-encoder=png --enable-muxer=image2pipe"
if [ ! -f "$OUT/ffmpeg" ] || ! grep -qF -- "$FSHA $FCONF" "$OUT/ffmpeg-SOURCE.txt" 2>/dev/null; then
    T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT              # FFmpeg cannot be built in a folder with a space in its path
    curl -fsSL "$FURL" -o "$T/ffmpeg.tar.xz"
    echo "$FSHA  $T/ffmpeg.tar.xz" | shasum -a 256 -c - >/dev/null || { echo "ffmpeg-$FV.tar.xz: wrong checksum"; exit 1; }
    tar -xf "$T/ffmpeg.tar.xz" -C "$T"; cd "$T/ffmpeg-$FV"
    ./configure $FCONF --extra-cflags=-mmacosx-version-min=12.0 --extra-ldflags=-mmacosx-version-min=12.0 >"$T/log" 2>&1 \
        && make -j"$(sysctl -n hw.ncpu)" ffmpeg >>"$T/log" 2>&1 || { tail -20 "$T/log"; exit 1; }
    cp ffmpeg "$OUT/ffmpeg"; cp COPYING.LGPLv2.1 "$OUT/ffmpeg-LICENSE.txt"
    { echo "ffmpeg is an unmodified FFmpeg $FV (LGPL 2.1 or later; see ffmpeg-LICENSE.txt)."
      echo "Source: $FURL"; echo "Built for macOS 12.0 and later by tools/mac/build_tools.sh; source SHA-256 and configure options:"
      echo "$FSHA $FCONF"; } > "$OUT/ffmpeg-SOURCE.txt"
    echo "built $OUT/ffmpeg"
fi
