/* vag2wav LEFT.vag RIGHT.vag OUT.wav - two mono PS2 VAG files (PS-ADPCM) -> one stereo 16-bit WAV.
   Does what cutaudio.py uses FFmpeg for (adpcm_psx decode + join), bit for bit, so that the macOS Setup needs no FFmpeg.
   Checked against FFmpeg with tools/mac/check_vag2wav.py. Plain C99, integer arithmetic only: same result on every machine. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const int F[5][2] = {{0, 0}, {60, 0}, {115, -52}, {98, -55}, {122, -60}};
static int16_t clip(int x) { return x > 32767 ? 32767 : x < -32768 ? -32768 : x; }
static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

static int16_t *decode(const char *path, size_t *n, uint32_t *rate) {
    FILE *f = fopen(path, "rb"); uint8_t h[48]; long size;
    if (!f || fread(h, 1, 48, f) != 48 || memcmp(h, "VAGp", 4)) { fprintf(stderr, "vag2wav: not a VAG file: %s\n", path); exit(1); }
    fseek(f, 0, SEEK_END); size = ftell(f) - 48; fseek(f, 48, SEEK_SET); *rate = be32(h + 16);
    size -= size % 16;
    uint8_t *d = malloc(size + 1); int16_t *out = malloc((size / 16 * 28 + 1) * sizeof *out);
    if (!d || !out || fread(d, 1, size, f) != (size_t)size) { fprintf(stderr, "vag2wav: cannot read %s\n", path); exit(1); }
    fclose(f);
    int s1 = 0, s2 = 0; size_t k = 0;
    for (long b = 0; b < size; b += 16) {
        int shift = d[b] & 15, filter = d[b] >> 4, flag = d[b + 1] & 7;
        if (filter > 4) { fprintf(stderr, "vag2wav: bad filter in %s\n", path); exit(1); }
        for (int i = 0; i < 28; i++) {
            int byte = d[b + 2 + i / 2], nib = i & 1 ? byte >> 4 : byte & 15, s = 0;
            if (flag < 7) {
                int scale = (int16_t)(nib << 12);
                s = clip((scale >> shift) + (s1 * F[filter][0] + s2 * F[filter][1]) / 64);
            }
            out[k++] = s; s2 = s1; s1 = s;
        }
    }
    free(d); *n = k; return out;
}

static void le(FILE *f, uint32_t v, int n) { while (n--) { fputc(v & 255, f); v >>= 8; } }

int main(int c, char **v) {
    size_t a, b; uint32_t ra, rb;
    if (c != 4) { fprintf(stderr, "usage: vag2wav LEFT.vag RIGHT.vag OUT.wav\n"); return 1; }
    int16_t *l = decode(v[1], &a, &ra), *r = decode(v[2], &b, &rb);
    if (ra != 44100 || rb != 44100) { fprintf(stderr, "vag2wav: %s is not 44100 Hz\n", v[1]); return 1; }
    size_t n = a < b ? a : b; uint32_t bytes = (uint32_t)n * 4; FILE *f = fopen(v[3], "wb");
    if (!f) { fprintf(stderr, "vag2wav: cannot write %s\n", v[3]); return 1; }
    fputs("RIFF", f); le(f, 36 + bytes, 4); fputs("WAVEfmt ", f); le(f, 16, 4); le(f, 1, 2); le(f, 2, 2); le(f, 44100, 4);
    le(f, 176400, 4); le(f, 4, 2); le(f, 16, 2); fputs("data", f); le(f, bytes, 4);
    for (size_t i = 0; i < n; i++) { le(f, (uint16_t)l[i], 2); le(f, (uint16_t)r[i], 2); }
    return fclose(f) ? 1 : 0;
}
