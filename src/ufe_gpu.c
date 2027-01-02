/* Single-owner native GXM renderer. Fences protect frame arenas, while
 * the display queue protects scanout. Reference mode is for timing only.
 * build_gpu.py extracts the MIT-licensed libvita2d programs locally. */
#include <psp2/display.h>
#include "ufe_gpu.h"
#include "ufe_bands.h"
#include <psp2/gxm.h>
#include <psp2/kernel/sysmem.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include "ufe_gxp.h"

enum {
    MAP_PLAIN, MAP_VERTEX_USSE, MAP_FRAGMENT_USSE,
    MAX_BLOCKS = 32, CLEAR_VERTICES = 24,
#ifdef UFE_REFERENCE
    SLOTS = 1,
#else
    SLOTS = 3,
#endif
    SCREEN_W = 960, SCREEN_H = 544, UI_W = 640, UI_H = 512, INDEX_COUNT = 63999
};
#define ALIGN_UP(n,a) (((n) + (a) - 1u) & ~((a) - 1u))
#define TRY(f) do { int result_ = (f); if (result_ < 0) return result_; } while (0)

_Static_assert(sizeof(UfeGpuVertex) == 24, "Unexpected vertex layout");
_Static_assert(INDEX_COUNT % 3 == 0 && INDEX_COUNT < 64000, "GXM U16 index limit");

typedef struct Block {
    SceUID id;
    void *base;
    unsigned mapping;
} Block;
typedef struct Pipeline {
    SceGxmShaderPatcherId vs_id, fs_id;
    SceGxmVertexProgram *vs;
    SceGxmFragmentProgram *fs[2];
    const SceGxmProgramParameter *wvp, *tint;
} Pipeline;
typedef struct Image {
    const uint32_t *key;
    int w, h;
    unsigned mode;
    SceGxmTexture texture;
} Image;
typedef struct Slot {
    SceGxmColorSurface color, screen;
    SceGxmDepthStencilSurface depth;
    SceGxmTexture layer, ui;
    SceGxmSyncObject *sync;
    SceGxmNotification fence;
    uint32_t *pixels, *display, *upload;
    UfeGpuVertex *vertices;
    uint16_t *indices;
    unsigned char *texels;
    int pending, ui_height;
    uint32_t damage;
} Slot;
typedef struct Gpu {
    int initialized, in_scene, error, width, height, stride;
    unsigned nblocks;
    Block blocks[MAX_BLOCKS];
    void *host;
    SceGxmContext *ctx;
    SceGxmRenderTarget *target;
    SceGxmShaderPatcher *patcher;
    SceGxmRenderTarget *display_target;
    Slot slots[SLOTS], *frame;
    unsigned next, front;
    int has_layer, displayed;
    unsigned staged_rows, uploaded;
    Pipeline pipes[2];
    float matrix[16];
    uint32_t *pixels;
    UfeGpuVertex *vertices;
    uint16_t *indices;
    unsigned char *texels;
    unsigned vertex_used, texel_used, image_count;
    Image images[UFE_GPU_MAX_TEXTURES];
    int last_pipe, last_blend, last_depth;
    Image *last_texture;
} Gpu;
static Gpu g;

static void display_swap(const void *data) {
    uint32_t *const *base = data;
    SceDisplayFrameBuf fb = {sizeof(fb), *base, SCREEN_W,
                             SCE_DISPLAY_PIXELFORMAT_A8B8G8R8, SCREEN_W, SCREEN_H};
    sceDisplaySetFrameBuf(&fb, SCE_DISPLAY_SETBUF_NEXTFRAME);
    sceDisplayWaitVblankStart();
}
static void *host_alloc(void *data, SceSize size) { (void)data; return malloc(size); }
static void host_free(void *data, void *p) { (void)data; free(p); }

static int mapped(void **out, unsigned bytes, int cdram, unsigned kind, unsigned *offset) {
    if (g.nblocks == MAX_BLOCKS) return UFE_GPU_ERR_MEMORY;
    unsigned size = ALIGN_UP(bytes, cdram ? 256u * 1024u : 4096u);
    SceUID id = sceKernelAllocMemBlock("ufe-gxm",
        cdram ? SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW : SCE_KERNEL_MEMBLOCK_TYPE_USER_RW_UNCACHE,
        size, NULL);
    if (id < 0 && cdram) return mapped(out, bytes, 0, kind, offset);
    if (id < 0) return id;
    void *base = NULL;
    int rc = sceKernelGetMemBlockBase(id, &base);
    if (rc >= 0) {
        if (kind == MAP_VERTEX_USSE) rc = sceGxmMapVertexUsseMemory(base, size, offset);
        else if (kind == MAP_FRAGMENT_USSE) rc = sceGxmMapFragmentUsseMemory(base, size, offset);
        else rc = sceGxmMapMemory(base, size, SCE_GXM_MEMORY_ATTRIB_RW);
    }
    if (rc < 0) {
        sceKernelFreeMemBlock(id);
        return rc;
    }
    g.blocks[g.nblocks++] = (Block){id, base, kind};
    *out = base;
    return 0;
}

static int make_context(void) {
    SceGxmInitializeParams init = {0};
    init.displayQueueMaxPendingCount = 2;
    init.displayQueueCallback = display_swap;
    init.displayQueueCallbackDataSize = sizeof(uint32_t *);
    init.parameterBufferSize = 4u * 1024u * 1024u;
    TRY(sceGxmInitialize(&init));
    g.initialized = 1;
    SceGxmContextParams ctx = {0};
    ctx.hostMemSize = SCE_GXM_MINIMUM_CONTEXT_HOST_MEM_SIZE;
    ctx.hostMem = g.host = malloc(ctx.hostMemSize);
    if (!g.host) return UFE_GPU_ERR_MEMORY;
    ctx.vdmRingBufferMemSize = SCE_GXM_DEFAULT_VDM_RING_BUFFER_SIZE;
    ctx.vertexRingBufferMemSize = SCE_GXM_DEFAULT_VERTEX_RING_BUFFER_SIZE;
    ctx.fragmentRingBufferMemSize = SCE_GXM_DEFAULT_FRAGMENT_RING_BUFFER_SIZE;
    ctx.fragmentUsseRingBufferMemSize = SCE_GXM_DEFAULT_FRAGMENT_USSE_RING_BUFFER_SIZE;
    TRY(mapped(&ctx.vdmRingBufferMem, ctx.vdmRingBufferMemSize, 0, MAP_PLAIN, NULL));
    TRY(mapped(&ctx.vertexRingBufferMem, ctx.vertexRingBufferMemSize, 0, MAP_PLAIN, NULL));
    TRY(mapped(&ctx.fragmentRingBufferMem, ctx.fragmentRingBufferMemSize, 0, MAP_PLAIN, NULL));
    TRY(mapped(&ctx.fragmentUsseRingBufferMem, ctx.fragmentUsseRingBufferMemSize,
               0, MAP_FRAGMENT_USSE, &ctx.fragmentUsseRingBufferOffset));
    TRY(sceGxmCreateContext(&ctx, &g.ctx));
    SceGxmShaderPatcherParams p = {0};
    p.hostAllocCallback = host_alloc;
    p.hostFreeCallback = host_free;
    p.bufferMemSize = p.vertexUsseMemSize = p.fragmentUsseMemSize = 64u * 1024u;
    TRY(mapped(&p.bufferMem, p.bufferMemSize, 0, MAP_PLAIN, NULL));
    TRY(mapped(&p.vertexUsseMem, p.vertexUsseMemSize, 0, MAP_VERTEX_USSE, &p.vertexUsseOffset));
    TRY(mapped(&p.fragmentUsseMem, p.fragmentUsseMemSize, 0, MAP_FRAGMENT_USSE, &p.fragmentUsseOffset));
    return sceGxmShaderPatcherCreate(&p, &g.patcher);
}

static void projection(int w, int h) {
    g.matrix[0] = 2.0f / w;
    g.matrix[5] = -2.0f / h;
    g.matrix[10] = 1.0f;
    g.matrix[12] = -1.0f;
    g.matrix[13] = g.matrix[15] = 1.0f;
}

#ifndef UFE_REFERENCE
static int sample_surface(SceGxmTexture *t, void *base, int w, int h) {
    TRY(sceGxmTextureInitLinear(t, base, SCE_GXM_TEXTURE_FORMAT_A8B8G8R8,w,h,1));
    TRY(sceGxmTextureSetMinFilter(t, SCE_GXM_TEXTURE_FILTER_LINEAR));
    TRY(sceGxmTextureSetMagFilter(t, SCE_GXM_TEXTURE_FILTER_LINEAR));
    TRY(sceGxmTextureSetUAddrMode(t, SCE_GXM_TEXTURE_ADDR_CLAMP));
    return sceGxmTextureSetVAddrMode(t, SCE_GXM_TEXTURE_ADDR_CLAMP);
}
#endif

static int make_surfaces(void) {
    SceGxmRenderTargetParams rt = {0};
    rt.width = g.width;
    rt.height = g.height;
    rt.scenesPerFrame = 1;
    rt.multisampleMode = SCE_GXM_MULTISAMPLE_NONE;
    rt.driverMemBlock = -1;
    TRY(sceGxmCreateRenderTarget(&rt, &g.target));
#ifndef UFE_REFERENCE
    rt.width = SCREEN_W;
    rt.height = SCREEN_H;
    TRY(sceGxmCreateRenderTarget(&rt, &g.display_target));
    volatile unsigned *notifications = sceGxmGetNotificationRegion();
    if (!notifications) return UFE_GPU_ERR_STATE;
    g.front = SLOTS - 1;
#endif
    for (unsigned i=0; i<SLOTS; ++i) {
        Slot *s = &g.slots[i];
        void *mem;
        TRY(mapped(&mem, g.stride * g.height * 4u, 1, MAP_PLAIN, NULL));
        s->pixels = mem;
        TRY(sceGxmColorSurfaceInit(&s->color, SCE_GXM_COLOR_FORMAT_A8B8G8R8,
            SCE_GXM_COLOR_SURFACE_LINEAR, SCE_GXM_COLOR_SURFACE_SCALE_NONE,
            SCE_GXM_OUTPUT_REGISTER_SIZE_32BIT, g.width, g.height, g.stride, mem));
        unsigned stride = ALIGN_UP(g.width, SCE_GXM_TILE_SIZEX);
        TRY(mapped(&mem, stride * ALIGN_UP(g.height, SCE_GXM_TILE_SIZEY) * 4u, 1, MAP_PLAIN, NULL));
        TRY(sceGxmDepthStencilSurfaceInit(&s->depth, SCE_GXM_DEPTH_STENCIL_FORMAT_S8D24,
            SCE_GXM_DEPTH_STENCIL_SURFACE_TILED, stride, mem, NULL));
        sceGxmDepthStencilSurfaceSetBackgroundDepth(&s->depth, 0.0f);
        TRY(mapped(&mem, (UFE_GPU_MAX_FRAME_VERTICES + CLEAR_VERTICES) * sizeof(UfeGpuVertex),
                   1, MAP_PLAIN, NULL));
        s->vertices = mem;
        TRY(mapped(&mem, INDEX_COUNT * sizeof(uint16_t), 0, MAP_PLAIN, NULL));
        s->indices = mem;
        for (unsigned j=0; j<INDEX_COUNT; ++j) s->indices[j] = (uint16_t)j;
        TRY(mapped(&mem, UFE_GPU_TEXTURE_BYTES, 1, MAP_PLAIN, NULL));
        s->texels = mem;
#ifndef UFE_REFERENCE
        s->fence.address = notifications+i;
        s->fence.value = *s->fence.address;
        TRY(sceGxmSyncObjectCreate(&s->sync));
        TRY(sample_surface(&s->layer, s->pixels, g.width, g.height));
        TRY(mapped(&mem, UI_W*UI_H*4u, 1, MAP_PLAIN, NULL));
        s->upload = mem;
        TRY(mapped(&mem, SCREEN_W*SCREEN_H*4u, 1, MAP_PLAIN, NULL));
        s->display = mem;
        TRY(sceGxmColorSurfaceInit(&s->screen, SCE_GXM_COLOR_FORMAT_A8B8G8R8,
            SCE_GXM_COLOR_SURFACE_LINEAR, SCE_GXM_COLOR_SURFACE_SCALE_NONE,
            SCE_GXM_OUTPUT_REGISTER_SIZE_32BIT, SCREEN_W, SCREEN_H, SCREEN_W, mem));
#endif
    }
    return 0;
}

static int start_frame(void) {
    Slot *s = &g.slots[g.next];
#ifndef UFE_REFERENCE
    // All input storage remains immutable until the final fragment pass retires.
    if (s->pending && *s->fence.address != s->fence.value)
        TRY(sceGxmNotificationWait(&s->fence));
    s->pending = 0;
#endif
    g.frame = s;
    g.pixels = s->pixels;
    g.vertices = s->vertices;
    g.indices = s->indices;
    g.texels = s->texels;
    g.vertex_used = g.texel_used = g.image_count = 0;
    return 0;
}

static int make_pipeline(int textured, const unsigned char *vertex, const unsigned char *fragment) {
    Pipeline *p = &g.pipes[textured];
    const SceGxmProgram *vs = (const SceGxmProgram *)vertex;
    const SceGxmProgram *fs = (const SceGxmProgram *)fragment;
    TRY(sceGxmProgramCheck(vs));
    TRY(sceGxmProgramCheck(fs));
    TRY(sceGxmShaderPatcherRegisterProgram(g.patcher, vs, &p->vs_id));
    TRY(sceGxmShaderPatcherRegisterProgram(g.patcher, fs, &p->fs_id));
    const SceGxmProgramParameter *pos = sceGxmProgramFindParameterByName(vs, "aPosition");
    int uniform_tint = textured && UFE_TINT_UNIFORM;
    const SceGxmProgramParameter *col = uniform_tint ? NULL : sceGxmProgramFindParameterByName(vs, "aColor");
    const SceGxmProgramParameter *uv = textured ? sceGxmProgramFindParameterByName(vs, "aTexcoord") : NULL;
    p->wvp = sceGxmProgramFindParameterByName(vs, "wvp");
    p->tint = uniform_tint ? sceGxmProgramFindParameterByName(fs, "uTintColor") : NULL;
    if (!pos || !p->wvp || (uniform_tint ? !p->tint : !col) || (textured && !uv))
        return UFE_GPU_ERR_SHADER;
    SceGxmVertexAttribute attr[3] = {
        {0, offsetof(UfeGpuVertex, x), SCE_GXM_ATTRIBUTE_FORMAT_F32, 3,
         sceGxmProgramParameterGetResourceIndex(pos)},
        {0, offsetof(UfeGpuVertex, rgba), SCE_GXM_ATTRIBUTE_FORMAT_U8N, 4,
         col ? sceGxmProgramParameterGetResourceIndex(col) : 0},
        {0, offsetof(UfeGpuVertex, u), SCE_GXM_ATTRIBUTE_FORMAT_F32, 2,
         uv ? sceGxmProgramParameterGetResourceIndex(uv) : 0}
    };
    if (uniform_tint) attr[1] = attr[2];
    SceGxmVertexStream stream = {sizeof(UfeGpuVertex), SCE_GXM_INDEX_SOURCE_INDEX_16BIT};
    TRY(sceGxmShaderPatcherCreateVertexProgram(g.patcher, p->vs_id, attr,
        textured && !uniform_tint ? 3 : 2, &stream, 1, &p->vs));
    SceGxmBlendInfo blend = {0};
    blend.colorMask = SCE_GXM_COLOR_MASK_ALL;
    blend.colorFunc = blend.alphaFunc = SCE_GXM_BLEND_FUNC_NONE;
    TRY(sceGxmShaderPatcherCreateFragmentProgram(g.patcher, p->fs_id,
        SCE_GXM_OUTPUT_REGISTER_FORMAT_UCHAR4, SCE_GXM_MULTISAMPLE_NONE,
        &blend, vs, &p->fs[0]));
    blend.colorFunc = blend.alphaFunc = SCE_GXM_BLEND_FUNC_ADD;
    blend.colorSrc = SCE_GXM_BLEND_FACTOR_SRC_ALPHA;
    blend.alphaSrc = SCE_GXM_BLEND_FACTOR_ONE;
    blend.colorDst = blend.alphaDst = SCE_GXM_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
    return sceGxmShaderPatcherCreateFragmentProgram(g.patcher, p->fs_id,
        SCE_GXM_OUTPUT_REGISTER_FORMAT_UCHAR4, SCE_GXM_MULTISAMPLE_NONE,
        &blend, vs, &p->fs[1]);
}

int ufe_gpu_init(int width, int height) {
    if (g.initialized) return !g.in_scene && width == g.width && height == g.height
        ? 0 : UFE_GPU_ERR_STATE;
    if (width < 16 || width > 1024 || height < 16 || height > 1024) return UFE_GPU_ERR_ARGUMENT;
    g.width = width;
    g.height = height;
    g.stride = ALIGN_UP(width, 32u);
    int rc = make_context();
    if (!rc) rc = make_surfaces();
    if (!rc) rc = start_frame();
    if (!rc) rc = make_pipeline(0, gxm_shader_color_v, gxm_shader_color_f);
    if (!rc) rc = make_pipeline(1, gxm_shader_texture_v, gxm_shader_texture_f);
    if (rc) ufe_gpu_shutdown();
    return rc;
}

void ufe_gpu_shutdown(void) {
    if (g.in_scene) sceGxmEndScene(g.ctx, NULL, NULL);
    if (g.ctx) sceGxmFinish(g.ctx); // teardown only
#ifndef UFE_REFERENCE
    if (g.displayed) sceGxmDisplayQueueFinish();
    for (unsigned i=0; i<SLOTS; ++i)
        if (g.slots[i].sync) sceGxmSyncObjectDestroy(g.slots[i].sync);
    if (g.display_target) sceGxmDestroyRenderTarget(g.display_target);
#endif
    for (unsigned i = 0; i < 2; i++) {
        Pipeline *p = &g.pipes[i];
        for (unsigned j = 0; j < 2; j++) {
            if (p->fs[j]) sceGxmShaderPatcherReleaseFragmentProgram(g.patcher, p->fs[j]);
        }
        if (p->vs) sceGxmShaderPatcherReleaseVertexProgram(g.patcher, p->vs);
        if (p->fs_id) sceGxmShaderPatcherUnregisterProgram(g.patcher, p->fs_id);
        if (p->vs_id) sceGxmShaderPatcherUnregisterProgram(g.patcher, p->vs_id);
    }
    if (g.patcher) sceGxmShaderPatcherDestroy(g.patcher);
    if (g.target) sceGxmDestroyRenderTarget(g.target);
    if (g.ctx) sceGxmDestroyContext(g.ctx);
    free(g.host);
    while (g.nblocks) {
        Block *b = &g.blocks[--g.nblocks];
        if (b->mapping == MAP_VERTEX_USSE) sceGxmUnmapVertexUsseMemory(b->base);
        else if (b->mapping == MAP_FRAGMENT_USSE) sceGxmUnmapFragmentUsseMemory(b->base);
        else sceGxmUnmapMemory(b->base);
        // The final scanout remains owned by the display until process exit.
        if (!g.displayed || b->base != g.slots[g.front].display)
            sceKernelFreeMemBlock(b->id);
    }
    if (g.initialized) sceGxmTerminate();
    memset(&g, 0, sizeof(g));
}

static int bind_image(const uint32_t *src, int width, int height, unsigned flags) {
    if (width < 1 || width > 4096 || height < 1 || height > 4096) return UFE_GPU_ERR_ARGUMENT;
    Image *image = g.last_texture;
    if (!image || image->key != src || image->w != width || image->h != height) {
        image = NULL;
        for (unsigned i = 0; i < g.image_count; i++) {
            Image *entry = &g.images[i];
            if (entry->key == src && entry->w == width && entry->h == height) {
                image = entry;
                break;
            }
        }
    }
    if (!image) {
        /* GXM linear RGBA textures have rows padded to eight pixels. */
        unsigned stride = ALIGN_UP(width, 8u);
        unsigned bytes = ALIGN_UP(stride * height * 4u, 64u);
        if (g.image_count == UFE_GPU_MAX_TEXTURES || bytes > UFE_GPU_TEXTURE_BYTES - g.texel_used)
            return UFE_GPU_ERR_TEXTURE_LIMIT;
        uint32_t *dst = (uint32_t *)(g.texels + g.texel_used);
        if (stride == (unsigned)width) {
            memcpy(dst, src, width * height * 4u);
        } else {
            for (int y = 0; y < height; y++)
                memcpy(dst + y * stride, src + y * width, width * 4u);
        }
        image = &g.images[g.image_count++];
        image->key = src;
        image->w = width;
        image->h = height;
        image->mode = ~0u;
        g.texel_used += bytes;
        TRY(sceGxmTextureInitLinear(&image->texture, dst, SCE_GXM_TEXTURE_FORMAT_A8B8G8R8,
                                    width, height, 1));
    }
    unsigned mode = flags & (UFE_GPU_LINEAR | UFE_GPU_CLAMP);
    if (image == g.last_texture && mode == image->mode) return 0;
    if (image->mode != mode) {
        SceGxmTextureFilter filter = (mode & UFE_GPU_LINEAR)
            ? SCE_GXM_TEXTURE_FILTER_LINEAR : SCE_GXM_TEXTURE_FILTER_POINT;
        SceGxmTextureAddrMode addr = (mode & UFE_GPU_CLAMP)
            ? SCE_GXM_TEXTURE_ADDR_CLAMP : SCE_GXM_TEXTURE_ADDR_REPEAT;
        TRY(sceGxmTextureSetMinFilter(&image->texture, filter));
        TRY(sceGxmTextureSetMagFilter(&image->texture, filter));
        TRY(sceGxmTextureSetUAddrMode(&image->texture, addr));
        TRY(sceGxmTextureSetVAddrMode(&image->texture, addr));
        image->mode = mode;
    }
    TRY(sceGxmSetFragmentTexture(g.ctx, 0, &image->texture));
    g.last_texture = image;
    return 0;
}

#if UFE_TINT_UNIFORM
static int bind_tint(const Pipeline *pipe, const UfeGpuVertex *vertices, unsigned count) {
    /* This shader reads one modulation colour per batch. Use the mean so
     * that differently lit vertices do not depend on their argument order. */
    unsigned r = 0, green = 0, b = 0, a = 0;
    for (unsigned i = 0; i < count; i++) {
        uint32_t color = vertices[i].rgba;
        r += color & 255u;
        green += (color >> 8) & 255u;
        b += (color >> 16) & 255u;
        a += color >> 24;
    }
    float scale = 1.0f / (255.0f * count);
    float rgba[4] = {r * scale, green * scale, b * scale, a * scale};
    void *uniforms = NULL;
    TRY(sceGxmReserveFragmentDefaultUniformBuffer(g.ctx, &uniforms));
    return sceGxmSetUniformDataF(uniforms, pipe->tint, 0, 4, rgba);
}
#endif

static int submit(const UfeGpuVertex *vertices, unsigned count,
                  const uint32_t *texture, int tw, int th, unsigned flags,
                  const SceGxmTexture *surface) {
    if (!count) return 0;
#ifdef UFE_REFERENCE
    if (!vertices || count % 3 || (flags & ~63u)) return UFE_GPU_ERR_ARGUMENT;
#endif
    if (count > UFE_GPU_MAX_DRAW_VERTICES ||
        count > UFE_GPU_MAX_FRAME_VERTICES + CLEAR_VERTICES - g.vertex_used)
        return UFE_GPU_ERR_VERTEX_LIMIT;
    int textured = texture != NULL || surface != NULL;
    int blend = !!(flags & (UFE_GPU_BLEND | UFE_GPU_ALPHA_APPROX));
    int depth = flags & (UFE_GPU_DEPTH_TEST | UFE_GPU_DEPTH_WRITE);
    Pipeline *p = &g.pipes[textured];
    if (textured != g.last_pipe) {
        sceGxmSetVertexProgram(g.ctx, p->vs);
        void *uniforms = NULL;
        TRY(sceGxmReserveVertexDefaultUniformBuffer(g.ctx, &uniforms));
        TRY(sceGxmSetUniformDataF(uniforms, p->wvp, 0, 16, g.matrix));
        g.last_pipe = textured;
        g.last_blend = -1;
        g.last_texture = NULL;
    }
    if (blend != g.last_blend) {
        sceGxmSetFragmentProgram(g.ctx, p->fs[blend]);
        g.last_blend = blend;
    }
    if (depth != g.last_depth) {
        sceGxmSetFrontDepthFunc(g.ctx, (depth & UFE_GPU_DEPTH_TEST)
            ? SCE_GXM_DEPTH_FUNC_GREATER_EQUAL : SCE_GXM_DEPTH_FUNC_ALWAYS);
        sceGxmSetFrontDepthWriteEnable(g.ctx, (depth & UFE_GPU_DEPTH_WRITE)
            ? SCE_GXM_DEPTH_WRITE_ENABLED : SCE_GXM_DEPTH_WRITE_DISABLED);
        g.last_depth = depth;
    }
    if (surface) {
        TRY(sceGxmSetFragmentTexture(g.ctx, 0, surface));
        g.last_texture = NULL;
    } else if (textured) TRY(bind_image(texture, tw, th, flags));
#if UFE_TINT_UNIFORM
    if (textured) TRY(bind_tint(p, vertices, count));
#endif
    UfeGpuVertex *dst = g.vertices + g.vertex_used;
    memcpy(dst, vertices, count * sizeof(*vertices));
    g.vertex_used += count;
    /* The public draw size can exceed GXM's 63999-index limit by 1536.
     * Split on triangle boundaries without changing depth or material state. */
    while (count) {
        unsigned n = count > INDEX_COUNT ? INDEX_COUNT : count;
        TRY(sceGxmSetVertexStream(g.ctx, 0, dst));
        TRY(sceGxmDraw(g.ctx, SCE_GXM_PRIMITIVE_TRIANGLES, SCE_GXM_INDEX_FORMAT_U16, g.indices, n));
        dst += n;
        count -= n;
    }
    return 0;
}

int ufe_gpu_draw(const UfeGpuVertex *vertices, unsigned count, const uint32_t *texture,
                 int tw, int th, unsigned flags) {
    if (!g.in_scene) return UFE_GPU_ERR_STATE;
    if (!g.error) g.error = submit(vertices, count, texture, tw, th, flags, NULL);
    return g.error;
}

static int quad(float left, float top, float right, float bottom, float z, uint32_t rgba,
                const uint32_t *image, unsigned mode) {
    UfeGpuVertex v[6] = {
        {left, top, z, rgba, 0, 0}, {right, top, z, rgba, 1, 0}, {left, bottom, z, rgba, 0, 1},
        {left, bottom, z, rgba, 0, 1}, {right, top, z, rgba, 1, 0}, {right, bottom, z, rgba, 1, 1}
    };
    return ufe_gpu_draw(v, 6, image, 8, 8, mode);
}

int ufe_gpu_begin(uint32_t clear_rgba) {
    if (!g.initialized || g.in_scene) return UFE_GPU_ERR_STATE;
    TRY(start_frame());
    projection(g.width, g.height);
    TRY(sceGxmBeginScene(g.ctx, 0, g.target, NULL, NULL, NULL, &g.frame->color, &g.frame->depth));
    g.in_scene = 1;
    g.error = 0;
    g.vertex_used = g.texel_used = g.image_count = 0;
    g.last_pipe = g.last_blend = g.last_depth = -1;
    g.last_texture = NULL;
    sceGxmSetCullMode(g.ctx, SCE_GXM_CULL_NONE);
    sceGxmSetViewport(g.ctx, g.width * 0.5f, g.width * 0.5f, g.height * 0.5f,
                      g.height * -0.5f, 0.0f, 1.0f);
    int rc = quad(0, 0, g.width, g.height, 0, clear_rgba, NULL, UFE_GPU_DEPTH_WRITE);
    if (rc < 0) {
        sceGxmEndScene(g.ctx, NULL, NULL);
        g.in_scene = 0;
    }
    return rc;
}

#ifndef UFE_REFERENCE
int ufe_gpu_end(void) {
    int rc = sceGxmEndScene(g.ctx, NULL, NULL);
    g.in_scene = 0;
    g.has_layer = !rc && !g.error;
    return rc ? rc : g.error;
}

static int blit(const SceGxmTexture *source, int w, int dw, int dh, unsigned blend) {
    const float x = (SCREEN_W-dw)*0.5f, y = (SCREEN_H-dh)*0.5f;
    const float u = w / (float)UI_W;
    const uint32_t white = 0xffffffffu;
    const UfeGpuVertex v[6] = {
        {x,y,0,white,0,0}, {x+dw,y,0,white,u,0}, {x,y+dh,0,white,0,1},
        {x,y+dh,0,white,0,1}, {x+dw,y,0,white,u,0}, {x+dw,y+dh,0,white,u,1}
    };
    return submit(v,6,NULL,0,0,blend,source);
}

void ufe_gpu_stage_cpu(void *shadow, const void *src, unsigned rows) {
    uint32_t damage = ufe_stage_bands(shadow,src,rows);
    if (rows != g.staged_rows) damage = UINT32_MAX;
    for (unsigned i=0; i<SLOTS; ++i) g.slots[i].damage |= damage;
    g.staged_rows = rows;
}

unsigned ufe_gpu_upload_bytes(void) { return g.uploaded; }

int ufe_gpu_present(const uint32_t *cpu, int w, int h, int dw, int dh) {
    if (!cpu || w<=0 || w>UI_W || h<=0 || h>UI_H || dw<=0 || dh<=0 ||
        dw>SCREEN_W || dh>SCREEN_H) return UFE_GPU_ERR_ARGUMENT;
    if (!g.has_layer) TRY(start_frame());
    Slot *s = g.frame;
    // Only the active rows of the CPU fallback are uploaded. The scene's
    // color surface is sampled directly in the same GXM fragment stream.
    if ((unsigned)h != g.staged_rows || w != UI_W) {
        // Blank frames and nonstandard display widths bypass the packed latch.
        g.staged_rows = 0;
        for (unsigned i=0; i<SLOTS; ++i) g.slots[i].damage = UINT32_MAX;
    }
    if (s->ui_height != h) {
        TRY(sample_surface(&s->ui,s->upload,UI_W,h));
        s->ui_height = h;
        s->damage = UINT32_MAX;
    }
    g.uploaded = ufe_upload_bands(s->upload,cpu,h,s->damage);
    s->damage = 0;
    projection(SCREEN_W,SCREEN_H);
    TRY(sceGxmBeginScene(g.ctx,0,g.display_target,NULL,NULL,s->sync,&s->screen,NULL));
    g.in_scene = 1;
    g.last_pipe = g.last_blend = g.last_depth = -1;
    g.last_texture = NULL;
    g.error = 0;
    sceGxmSetCullMode(g.ctx,SCE_GXM_CULL_NONE);
    sceGxmSetViewport(g.ctx,SCREEN_W*0.5f,SCREEN_W*0.5f,SCREEN_H*0.5f,-SCREEN_H*0.5f,0,1);
    int rc = 0;
    if (dw!=SCREEN_W || dh!=SCREEN_H)
        rc = quad(0,0,SCREEN_W,SCREEN_H,0,0xff000000u,NULL,0);
    if (!rc) rc = blit(&s->ui,w,dw,dh,0);
    if (!rc && g.has_layer) rc = blit(&s->layer,UI_W,dw,dh,UFE_GPU_BLEND);
    ++s->fence.value;
    int end = sceGxmEndScene(g.ctx,NULL,&s->fence);
    g.in_scene = g.has_layer = 0;
    if (end < 0) return end;
    s->pending = 1;
    if (rc) return rc;
    TRY(sceGxmPadHeartbeat(&s->screen,s->sync));
    TRY(sceGxmDisplayQueueAddEntry(g.slots[g.front].sync,s->sync,&s->display));
    g.displayed = 1;
    g.front = g.next;
    g.next = (g.next+1)%SLOTS;
    return 0;
}
#else
int ufe_gpu_end(uint32_t *pixels, int stride_pixels) {
    if (!g.in_scene) return UFE_GPU_ERR_STATE;
    int rc = sceGxmEndScene(g.ctx, NULL, NULL);
    sceGxmFinish(g.ctx);
    g.in_scene = 0;
    if (rc < 0) return rc;
    if (g.error) return g.error;
    if (pixels) {
        if (stride_pixels < g.width || stride_pixels > 0x100000) return UFE_GPU_ERR_ARGUMENT;
        if (stride_pixels == g.width && g.width == g.stride)
            memcpy(pixels, g.pixels, g.width * g.height * 4u);
        else
            for (int y = 0; y < g.height; y++)
                memcpy(pixels + y * stride_pixels, g.pixels + y * g.stride, g.width * 4u);
    }
    return 0;
}

static int close_color(uint32_t actual, uint32_t expected) {
    for (int c = 0; c < 4; c++, actual >>= 8, expected >>= 8) {
        if (abs((int)(actual & 255u) - (int)(expected & 255u)) > 2) return 0;
    }
    return 1;
}

int ufe_gpu_probe(uint32_t samples[4]) {
    if (!samples) return UFE_GPU_ERR_ARGUMENT;
    memset(samples, 0, 4 * sizeof(uint32_t));
    if (!g.initialized || g.in_scene) return UFE_GPU_ERR_STATE;
    const uint32_t clear = 0xff332211u, near = 0xff0000ffu, far = 0xff00ff00u;
    const uint32_t blue = 0xffff0000u, second = 0xff42c298u;
    uint32_t image[8 * 8], white[8 * 8];
    for (int i = 0; i < 64; i++) {
        image[i] = blue;
        white[i] = 0xffffffffu;
    }
    const unsigned zmode = UFE_GPU_DEPTH_WRITE | UFE_GPU_DEPTH_TEST;
    float x = g.width / 8.0f, y = g.height / 8.0f;
    /* Some hosts skip their first offscreen store until they see a CPU
     * read. Warm up with a disposable scene, then verify two real stores. */
    const volatile uint32_t *pixels = g.pixels;
    TRY(ufe_gpu_begin(0xff13579bu));
    TRY(ufe_gpu_end(NULL, 0));
    (void)pixels[0];
    TRY(ufe_gpu_begin(clear));
    /* Near red must survive a later far green draw. Use off-centre test
     * regions so that an upside-down projection cannot pass the check. */
    quad(x, y, 3*x, 3*y, 0.75f, near, NULL, zmode);
    quad(x, y, 3*x, 3*y, 0.25f, far, NULL, zmode);
    quad(5*x, y, 7*x, 3*y, 0.75f, 0xffffffffu, image, zmode | UFE_GPU_CLAMP);
    quad(5*x, y, 7*x, 3*y, 0.25f, far, white, zmode | UFE_GPU_CLAMP);
    TRY(ufe_gpu_end(NULL, 0));
    samples[0] = pixels[(g.height * 3 / 4) * g.stride + g.width / 4];
    samples[1] = pixels[(g.height / 4) * g.stride + g.width / 4];
    samples[2] = pixels[(g.height / 4) * g.stride + g.width * 3 / 4];
    TRY(ufe_gpu_begin(second));
    TRY(ufe_gpu_end(NULL, 0));
    samples[3] = pixels[(g.height / 4) * g.stride + g.width / 4];
    if (!close_color(samples[0], clear) || !close_color(samples[3], second))
        return UFE_GPU_ERR_READBACK;
    if (!close_color(samples[1], near)) return UFE_GPU_ERR_DEPTH;
    if (!close_color(samples[2], blue)) return UFE_GPU_ERR_TEXTURE;
    return 0;
}
#endif
