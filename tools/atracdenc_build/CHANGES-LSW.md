# Changes to atracdenc 0.2.3

This is atracdenc 0.2.3 (https://github.com/dcherednik/atracdenc, LGPL 2.1, see `LICENSE`) with these changes for the PSP build:

- 2026-12-09: `AT3P_FRAMESZ` (environment) sets the size of an ATRAC3plus frame; `--container raw` writes the frames without a container
  (`src/raw_output.h`, `src/main.cpp`, `src/atrac/at3p/at3p.cpp`, `at3p_bitstream.cpp`, `at3p_bitstream_impl.h`); a plain reader for 16-bit
  WAV files instead of the Media Foundation one (`src/pcm_io_wavfile.cpp`).
- 2026-12-23: the same frames in less time (`src/lib/libgha/src/gha.c`, `gha_kernel.h`, `src/atrac/at3p/at3p_bitstream.cpp`).
- 2026-12-24: the same frames on every system: `src/lib/detmath` (musl's sin, cos, atan, log10, pow and exp2) in the place of the C
  library's, and sorts that keep the order of equal values (`src/atrac/at3p/at3p_gha.cpp`, `src/atrac/atrac_scale.cpp`, `gha.c`, `gha_kernel.h`).

`build_zig.sh` builds it for Windows, `../mac/build_tools.sh` for macOS.
