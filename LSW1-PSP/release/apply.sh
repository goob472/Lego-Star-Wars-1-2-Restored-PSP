#!/bin/sh
# LEGO Star Wars (LSW1) for PSP - builds LSW1_PSP.iso from your own LSW2 PSP and LSW1 PS2 discs.
# usage: ./apply.sh [lsw2_psp.iso] [lsw1_ps2.iso]      (needs xdelta3: apt/brew/pacman install xdelta3)
set -e
cd "$(dirname "$0")"
PSP=${1:-lsw2_psp.iso}; PS2=${2:-lsw1_ps2.iso}; OUT=LSW1_PSP.iso
XD=$(command -v xdelta3 || echo ./xdelta3)
md5() { if command -v md5sum >/dev/null; then md5sum "$1" | cut -c1-32; else md5 -q "$1"; fi; }
check() {
  printf 'Checking %s ... ' "$1"; [ -f "$1" ] || { echo "not found"; exit 1; }
  h=$(md5 "$1"); [ "$h" = "$2" ] && echo OK || { echo "MD5 $h, expected $2 (wrong dump/region?)"; exit 1; }
}
check "$PSP" 16e1d0b9aef892b5794996b36d2a7b1b
check "$PS2" 48cf20e6476d6f4f20992522a2d2d37e
echo "Joining the two discs into a temporary source file (about 3.1 GB)..."
cat "$PSP" "$PS2" > source.tmp
trap 'rm -f source.tmp' EXIT
echo "Applying patch..."
"$XD" -d -f -B 2147483648 -s source.tmp lsw1_psp.xdelta "$OUT"
check "$OUT" 119a238738b21a90a1beacc86a20d165
echo "Done: $OUT"
