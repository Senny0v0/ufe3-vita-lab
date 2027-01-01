#pragma once
#include <stdint.h>
#include <string.h>

// CPU-only shadow and 16-row damage bits for the 640 x <=512 GS fallback.
// Compare while latching into the existing cached CPU shadow. Never read
// the GPU's mapped upload texture to decide what changed.
enum { UFE_ROW_BYTES = 640 * 4, UFE_BAND_ROWS = 16 };
static inline uint32_t ufe_stage_bands(void *shadow, const void *source, unsigned rows) {
    unsigned char *dst = (unsigned char *)shadow;
    const unsigned char *src = (const unsigned char *)source;
    uint32_t dirty = 0;
    for (unsigned y = 0; y < rows; y += UFE_BAND_ROWS) {
        const unsigned off = y * UFE_ROW_BYTES;
        const unsigned n = (rows-y < UFE_BAND_ROWS ? rows-y : UFE_BAND_ROWS) * UFE_ROW_BYTES;
        if (memcmp(dst+off,src+off,n)) {
            memcpy(dst+off,src+off,n);
            dirty |= 1u << (y / UFE_BAND_ROWS);
        }
    }
    return dirty;
}

// Masks accumulate independently for each slot. Coalesce consecutive
// changed bands. No shifts by 32, even for a full 512-row texture.
static inline unsigned ufe_upload_bands(void *mapped, const void *shadow,
                                        unsigned rows, uint32_t mask) {
    unsigned char *dst = (unsigned char *)mapped;
    const unsigned char *src = (const unsigned char *)shadow;
    const unsigned count = (rows + UFE_BAND_ROWS - 1)/UFE_BAND_ROWS;
    unsigned copied = 0;
    if (count < 32) mask &= (1u << count)-1;
    while (mask) {
        unsigned first = __builtin_ctz(mask);
        uint32_t run = mask >> first;
        unsigned end = first + (run == UINT32_MAX ? 32u : (unsigned)__builtin_ctz(~run));
        unsigned y = first * UFE_BAND_ROWS;
        unsigned limit = end * UFE_BAND_ROWS;
        unsigned bytes = ((limit < rows ? limit : rows) - y) * UFE_ROW_BYTES;
        memcpy(dst+y*UFE_ROW_BYTES,src+y*UFE_ROW_BYTES,bytes);
        copied += bytes;
        mask = end == 32 ? 0 : mask & (UINT32_MAX << end);
    }
    return copied;
}
