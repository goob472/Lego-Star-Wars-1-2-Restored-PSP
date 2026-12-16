/* rt.c - minimal freestanding runtime for injected C (only linked in if referenced; --gc-sections). */
typedef unsigned int size_t;
#define NB __attribute__((no_builtin))
/* Word copies when both pointers share their alignment mod 4 (the common case: structs, bh_args), bytes otherwise and for
   the ends. Same results as a byte loop; memmove keeps its direction. -fno-builtin keeps clang from turning these loops
   back into calls of themselves. */
#define AL(p) ((unsigned)(p) & 3)
NB void *memcpy(void *d, const void *s, size_t n) {
    unsigned char *a = d; const unsigned char *b = s;
    if (AL(a) == AL(b)) {
        while (n && AL(a)) { *a++ = *b++; n--; }
        unsigned *wa = (unsigned *)a; const unsigned *wb = (const unsigned *)b;
        for (; n >= 4; n -= 4) *wa++ = *wb++;
        a = (unsigned char *)wa; b = (const unsigned char *)wb;
    }
    while (n--) *a++ = *b++;
    return d;
}
NB void *memmove(void *d, const void *s, size_t n) {
    unsigned char *a = d; const unsigned char *b = s;
    if (a < b) return memcpy(d, s, n);         /* forward copy: each word is read before anything at or past it is written */
    a += n; b += n;
    if (AL(a) == AL(b)) {
        while (n && AL(a)) { *--a = *--b; n--; }
        unsigned *wa = (unsigned *)a; const unsigned *wb = (const unsigned *)b;
        for (; n >= 4; n -= 4) *--wa = *--wb;
        a = (unsigned char *)wa; b = (const unsigned char *)wb;
    }
    while (n--) *--a = *--b;
    return d;
}
NB void *memset(void *d, int c, size_t n) {
    unsigned char *a = d; unsigned char v = (unsigned char)c;
    while (n && AL(a)) { *a++ = v; n--; }
    unsigned w = v * 0x01010101u, *wa = (unsigned *)a;
    for (; n >= 4; n -= 4) *wa++ = w;
    a = (unsigned char *)wa;
    while (n--) *a++ = v;
    return d;
}
#undef AL
NB int memcmp(const void *x, const void *y, size_t n) {
    const unsigned char *a = x, *b = y;
    for (; n; n--, a++, b++) if (*a != *b) return *a - *b;
    return 0;
}
NB size_t strlen(const char *s) { const char *p = s; while (*p) p++; return (size_t)(p - s); }
