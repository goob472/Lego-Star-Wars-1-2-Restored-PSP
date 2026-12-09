#!/bin/sh
# Host self test of ../l1trim.c (clipper, vertex layouts, synthetic scene end to end). Run from anywhere:
#   sh work/lsw1_levels/pending/trim/test/run_selftest.sh
# The exe goes to $TMP (nothing is left in the project); zig caches go to work/zigcache as the build's do.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../../../.." && pwd)"
OUT="${TMPDIR:-${TMP:-/tmp}}/l1trim_host.exe"
export ZIG_LOCAL_CACHE_DIR="$ROOT/work/zigcache" ZIG_GLOBAL_CACHE_DIR="$ROOT/work/zigcache"
"$ROOT/tools/zig-x86_64-windows-0.17.1/zig.exe" cc -target x86-windows-gnu -O1 -msse2 -mfpmath=sse -Wall -Wno-unused-function \
  -o "$OUT" "$HERE/l1trim_host.c"
"$OUT"
