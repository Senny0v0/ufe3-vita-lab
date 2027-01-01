#ifndef UFE_GPU_H
#define UFE_GPU_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Single owner, single thread, no display takeover. Pixel order in RAM is RGBA.
 * Positions are in top-left-origin framebuffer pixels. Larger z (0..1) is nearer.
 * Input triangles are independent. Texture coordinates are normalized. */
typedef struct UfeGpuVertex {
    float x, y, z;
    uint32_t rgba;
    float u, v;
} UfeGpuVertex;

enum {
    UFE_GPU_DEPTH_TEST = 1,          /* >= */
    UFE_GPU_DEPTH_WRITE = 2,
    UFE_GPU_BLEND = 4,               /* source alpha over destination */
    UFE_GPU_LINEAR = 8,
    UFE_GPU_ALPHA_APPROX = 16,       /* source alpha, not a fragment discard */
    UFE_GPU_CLAMP = 32,              /* default repeat on both axes */
    UFE_GPU_MAX_DRAW_VERTICES = 65535,
    UFE_GPU_MAX_FRAME_VERTICES = 98304,
    UFE_GPU_MAX_TEXTURES = 128,
    UFE_GPU_TEXTURE_BYTES = 8 * 1024 * 1024
};

enum {
    UFE_GPU_ERR_STATE = -1, UFE_GPU_ERR_ARGUMENT = -2,
    UFE_GPU_ERR_MEMORY = -3, UFE_GPU_ERR_SHADER = -4,
    UFE_GPU_ERR_VERTEX_LIMIT = -5, UFE_GPU_ERR_TEXTURE_LIMIT = -6,
    UFE_GPU_ERR_READBACK = -7, UFE_GPU_ERR_DEPTH = -8,
    UFE_GPU_ERR_TEXTURE = -9
};

/* All int functions return 0 on success, else a negative code (including raw
 * GXM errors). A failed draw poisons the current frame. Call end to drain it.
 * A failed begin or init needs no cleanup. Repeated init with the same size
 * between frames is harmless. */
int ufe_gpu_init(int width, int height);
int ufe_gpu_begin(uint32_t clear_rgba);
/* texture == NULL means untextured. Tightly packed texture texels are copied
 * on first use of (pointer,width,height) in this scene. Do not recycle/mutate
 * that pointer before end. Vertices may be reused immediately after draw. */
int ufe_gpu_draw(const UfeGpuVertex *vertices, unsigned count,
                 const uint32_t *texture, int tw, int th, unsigned flags);
/* Synchronous. pixels may be NULL to finish and discard. A failed draw
 * prevents any partial result from being copied to the destination. */
int ufe_gpu_end(uint32_t *pixels, int stride_pixels);
/* Optional after init. Probes actual clear, Z-order, texture and a second
 * scene. Four samples in that order, no filesystem accesses or screen flips. */
int ufe_gpu_probe(uint32_t samples[4]);
void ufe_gpu_shutdown(void);

#ifdef __cplusplus
}
#endif

#endif
