// Minimal native presenter for this runner's RGBA texture and controller.
// Linked only into the direct-display variants. No SDL/EGL context required.
#include <raylib.h>
#include <psp2/ctrl.h>
#include <psp2/display.h>
#include <psp2/kernel/sysmem.h>
#include <psp2/kernel/threadmgr.h>
#include <psp2/kernel/processmgr.h>
#include <psp2/io/fcntl.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "manual_keys.h"
#include "ufe_stages.h"
#include "ufe_gpu.h"
static_assert(SCE_CTRL_SELECT==1u && SCE_CTRL_START==8u && SCE_CTRL_UP==16u &&
              SCE_CTRL_RIGHT==32u && SCE_CTRL_DOWN==64u && SCE_CTRL_LEFT==128u &&
              SCE_CTRL_LTRIGGER==256u && SCE_CTRL_RTRIGGER==512u &&
              SCE_CTRL_TRIANGLE==4096u && SCE_CTRL_CIRCLE==8192u &&
              SCE_CTRL_CROSS==16384u && SCE_CTRL_SQUARE==32768u);
static ManualKeys manualKeys;
extern "C" bool sampleManualKeys(uint32_t buttons,bool valid,bool enabled,uint32_t ms) {
    return manualKeys.sample(buttons,valid,enabled,ms);
}
extern "C" uint16_t readManualKeys(uint64_t tick,uint16_t state) {
    return manualKeys.read(tick,state);
}
extern "C" uint32_t savedManualKeys() {return manualKeys.saved();}
extern "C" uint32_t manualRunLimit() {
    return 3600u;
}

namespace {
constexpr unsigned ScreenW = 960, ScreenH = 544, TexW = 640, TexH = 512;
#ifdef UFE_REFERENCE
constexpr unsigned SurfaceBytes = 2u * 1024u * 1024u;
static_assert(ScreenW * ScreenH * 4u <= SurfaceBytes);
SceUID displayBlock = -1;
uint32_t *buffer[2]{}, *texture = nullptr;
unsigned backIndex = 0;
#else
// UpdateTextureRec receives persistent storage from UploadFrame. This
// pointer is consumed on the same thread before the next update.
const uint32_t *texture = nullptr;
alignas(16) uint32_t owned[TexW * TexH]{};
#endif
uint32_t visibleChanges = 0;
bool rgbDirty = true;
unsigned uploaded = 0, changed = 0, submissions = 0, shown = 0, failures = 0;
uint32_t bytesKb = 0, compareUs = 0, scaleUs = 0, waitUs = 0;
uint64_t startUs = 0, nextSample = 5000000;
bool dirty = true, render = false, ready = false, swapped = false;
int lastW = 0, lastH = 0, lastDstW = 0, lastDstH = 0;
#ifdef UFE_REFERENCE
struct Size { int w, h; };
Size lastSize[2]{};
uint16_t xMap[ScreenW], yMap[ScreenH];
#endif
const char *samplePath = "ux0:data/UFDR00001/display.tsv";

uint64_t nowUs() { return sceKernelGetSystemTimeWide(); }

struct Sample { uint32_t us, tick, scene, swaps, vblank, rgb; };
constexpr int MaxSamples = 2048;
Sample samples[MaxSamples];
uint32_t currentTick = 0, currentScene = 0, previousTick = UINT32_MAX;
int numSamples = 0;
const char *framesPath = "ux0:data/UFDR00001/frames.tsv";

#ifdef UFE_PROFILE_STAGES
ufe_stage::Window window;
#ifdef UFE_REFERENCE
constexpr const char *stagePath="ux0:data/UFDR00001/stages-reference.tsv";
#else
constexpr const char *stagePath="ux0:data/UFDR00001/stages-v2.tsv";
#endif
void startStages() {
    // Some Vita3K builds ignore O_TRUNC before subsequent O_APPEND opens.
    // Start only this variant's generated report anew on each run.
    sceIoRemove(stagePath);
    const auto stageFile=sceIoOpen(stagePath,SCE_O_CREAT|SCE_O_TRUNC|SCE_O_WRONLY,0666);
    if(stageFile<0){ ++failures; return; }
    constexpr char cols[]="first_tick\tlast_tick\tsamples\tskipped_ticks\tstage\tmedian_us\tp95_us\n";
    if(sceIoWrite(stageFile,cols,sizeof(cols)-1)!=int(sizeof(cols)-1)) ++failures;
    sceIoClose(stageFile);
}
void flushStages() {
    if (!window.count) return;
    constexpr const char *names[]={"ee","vif_vu","gs","gxm","merge","display"};
    char lines[640];
    unsigned at=0;
    for (unsigned i=0; i<ufe_stage::Count; ++i) {
        uint32_t median, p95;
        window.stats(i,median,p95);
        const int n=std::snprintf(lines+at,sizeof(lines)-at,"%u\t%u\t%u\t%u\t%s\t%u\t%u\n",
            window.first,window.last,window.count,window.gaps,names[i],median,p95);
        if(n>0 && unsigned(n)<sizeof(lines)-at) at+=unsigned(n);
    }
    // A guarded exit or an external stop should leave complete earlier windows.
    const auto fd=sceIoOpen(stagePath,SCE_O_APPEND|SCE_O_WRONLY,0666);
    if(fd<0) ++failures;
    else {
        if(sceIoWrite(fd,lines,at)!=int(at)) ++failures;
        sceIoClose(fd);
    }
    window.reset();
}
#endif

void captureSample(bool presented) {
    if (previousTick == currentTick && !presented) return;
    if (numSamples == MaxSamples) { ++failures; return; }
    previousTick = currentTick;
    samples[numSamples++] = {uint32_t(nowUs() - startUs), currentTick, currentScene, shown,
                             presented ? uint32_t(sceDisplayGetVcount()) : 0u, visibleChanges};
}
void dumpSamples(bool first) {
    if (!numSamples && !first) return;
    const SceUID fd = sceIoOpen(framesPath, SCE_O_CREAT | SCE_O_WRONLY |
        (first ? SCE_O_TRUNC : SCE_O_APPEND), 0666);
    if (fd < 0) { ++failures; return; }
#ifdef UFE_REFERENCE
    constexpr char header[] = "us\ttick\tscene\tswaps\tvblank\trgb\n";
#else
    constexpr char header[] = "us\ttick\tscene\tqueued\tvblank_at_submit\tunused\n";
#endif
    if (first) sceIoWrite(fd, header, sizeof(header)-1);
    static char text[65536];
    unsigned at = 0;
    for (int i = 0; i < numSamples; ++i) {
        const auto &p = samples[i];
        if (sizeof(text)-at < 64) {
            if (sceIoWrite(fd, text, at) != int(at)) ++failures;
            at = 0;
        }
        int n = std::snprintf(text+at, sizeof(text)-at, "%u\t%u\t%u\t%u\t%u\t%u\n",
                              p.us, p.tick, p.scene, p.swaps, p.vblank, p.rgb);
        if (n > 0 && n < 64) at += unsigned(n); else ++failures;
    }
    if (at && sceIoWrite(fd, text, at) != int(at)) ++failures;
    sceIoClose(fd);
    numSamples = 0;
}

void record(bool first, bool final = false) {
    const auto elapsed = nowUs() - startUs;
    if (!first && !final && elapsed < nextSample) return;
    dumpSamples(first);
    nextSample = (elapsed / 5000000 + 1) * 5000000;
    const SceUID fd = sceIoOpen(samplePath, SCE_O_CREAT | SCE_O_WRONLY |
        (first ? SCE_O_TRUNC : SCE_O_APPEND), 0666);
    if (fd < 0) return;
    constexpr char header[] =
        "ms\tuploads\tchanges\tdraws\tswaps\tfaults\tkib\tupdate_us\tscale_us\twait_us\tw\th\n";
    if (first) sceIoWrite(fd, header, sizeof(header)-1);
    char line[240];
    const int n = std::snprintf(line, sizeof(line),
        "%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%d\t%d\n",
        unsigned(elapsed / 1000), uploaded, changed, submissions, shown, failures,
        bytesKb, compareUs, scaleUs, waitUs, lastW, lastH);
    if (n > 0 && size_t(n) < sizeof(line)) sceIoWrite(fd, line, n);
    sceIoClose(fd);
}

void update(const void *data, unsigned w, unsigned h, bool borrowed=false) {
    UFE_STAGE(Display);
#ifndef UFE_REFERENCE
    if(!data || w!=TexW || !h || h>TexH) { ++failures; return; }
    if (borrowed) texture=static_cast<const uint32_t*>(data);
    else { std::memcpy(owned,data,TexW*h*4u); texture=owned; }
    dirty = true;
    ++uploaded;
    ++changed;
#else
    if (!texture || !data || w != TexW || !h || h > TexH) { ++failures; return; }
    const auto t = nowUs();
    const size_t n = w * h * 4u;
    ++uploaded;
    bytesKb += n / 1024u;
    if (!dirty && std::memcmp(texture, data, n) == 0) {
        compareUs += unsigned(nowUs() - t);
        return;
    }
    // The display ignores the high byte. Keep the exact texture for
    // validation, and separately count changes visible in RGB.
    if (!rgbDirty) {
        for (size_t i=0; i<n/4u; ++i) {
            uint32_t value;
            std::memcpy(&value, static_cast<const uint8_t*>(data)+i*4u, 4u);
            if ((texture[i]^value)&0x00ffffffu) { rgbDirty = true; break; }
        }
    }
    std::memcpy(texture, data, n);
    ++changed;
    dirty = true;
    compareUs += unsigned(nowUs() - t);
#endif
}

// The EE pad backend calls IsGamepadAvailable(0) before reading the
// buttons and sticks of each packet. Preserve one coherent sample for it.
// Main-thread START diagnostics read independently in ps2_runtime.cpp.
SceCtrlData packet{};
SceCtrlData readPad() {
    SceCtrlData p{};
    p.lx = p.ly = p.rx = p.ry = 128;
    sceCtrlPeekBufferPositive(0, &p, 1);
    return p;
}
} // namespace

void reportGuestTick(uint32_t tick, uint32_t scene) {
    currentTick = tick;
    currentScene = scene;
}

extern "C" {
void __wrap_InitWindow(int, int, const char *) {
    startUs = nowUs();
    sceCtrlSetSamplingMode(SCE_CTRL_MODE_ANALOG_WIDE);
#ifdef UFE_PROFILE_STAGES
    startStages();
#endif
#ifdef UFE_REFERENCE
    if (displayBlock < 0)
        displayBlock = sceKernelAllocMemBlock("ps2_frame", SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW,
                                          2u * SurfaceBytes, nullptr);
    void *base = nullptr;
    if (displayBlock < 0 || sceKernelGetMemBlockBase(displayBlock, &base) < 0 || !base) {
        ++failures;
        record(true);
        return;
    }
    buffer[0] = static_cast<uint32_t *>(base);
    buffer[1] = buffer[0] + SurfaceBytes / 4u;
    dirty = true;
    texture = static_cast<uint32_t *>(std::calloc(TexW * TexH, 4u));
    ready = texture != nullptr;
    if (!ready) ++failures;
#else
    ready = true;
    texture = owned;
#endif
#ifdef UFE_PROFILE_STAGES
    record(true);
#endif
}
bool __wrap_IsWindowReady() { return ready; }
bool __wrap_WindowShouldClose() { return !ready; }
void __wrap_CloseWindow() {
#ifdef UFE_PROFILE_STAGES
    flushStages();
    record(false, true);
#endif
#ifdef UFE_REFERENCE
    if (displayBlock < 0 && !texture) return;
    // Vita3K can continue to use the last queued frame after a null update.
    // Keep any published CDRAM mapped through process teardown. Reuse it on
    // a re-open and release only a block that was never submitted.
    if (swapped) {
        sceDisplayWaitVblankStart();
    } else if (displayBlock >= 0) {
        sceKernelFreeMemBlock(displayBlock);
        displayBlock = -1;
        buffer[0] = buffer[1] = nullptr;
    }
    std::free(texture);
#endif
    texture = nullptr;
    ready = false;
}
int __wrap_GetScreenWidth() { return ScreenW; }
int __wrap_GetScreenHeight() { return ScreenH; }
void __wrap_SetTargetFPS(int) {} // The GXM display queue paces scanout.
void __wrap_PollInputEvents() {} // The controller backend polls SceCtrl directly.
Texture2D __wrap_LoadTextureFromImage(Image img) {
    if (img.data && img.width == int(TexW) && img.height == int(TexH))
        update(img.data, TexW, TexH);
    return {1, int(TexW), int(TexH), 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8};
}
void __wrap_UnloadTexture(Texture2D) {}
void __wrap_UpdateTexture(Texture2D, const void *p) { update(p, TexW, TexH); }
void __wrap_UpdateTextureRec(Texture2D, Rectangle r, const void *p) {
    if (r.x != 0 || r.y != 0 || r.width != TexW || r.height < 1 || r.height > TexH) {
        ++failures;
        return;
    }
    update(p, unsigned(r.width), unsigned(r.height), true);
}
void __wrap_BeginDrawing() { render = false; }
void __wrap_ClearBackground(Color) {} // Black borders are cleared on mode changes.
void __wrap_DrawTexturePro(Texture2D, Rectangle src, Rectangle dst, Vector2, float, Color) {
    UFE_STAGE(Display);
    if (!ready) return;
    const int w = std::clamp(int(src.width), 1, int(TexW));
    const int h = std::clamp(int(src.height), 1, int(TexH));
    const int dw = std::clamp(int(dst.width + .5f), 1, int(ScreenW));
    const int dh = std::clamp(int(dst.height + .5f), 1, int(ScreenH));
    const bool mode = w != lastW || h != lastH || dw != lastDstW || dh != lastDstH;
    if (!dirty && !mode) return;
#ifndef UFE_REFERENCE
    lastW=w; lastH=h; lastDstW=dw; lastDstH=dh;
    const int rc=ufeSceneShow(texture,w,h,dw,dh);
    if (rc) { ++failures; ready=false; return; }
#ifdef UFE_PROFILE_STAGES
    bytesKb += ufe_gpu_upload_bytes()/1024u;
#endif
    render=true;
#else
    const auto t = nowUs();
    if (mode) {
        for (int x = 0; x < dw; ++x) xMap[x] = uint16_t(((2*x + 1) * w) / (2*dw));
        for (int y = 0; y < dh; ++y) yMap[y] = uint16_t(((2*y + 1) * h) / (2*dh));
        lastW = w; lastH = h; lastDstW = dw; lastDstH = dh;
        rgbDirty = true;
    }
    auto *base = buffer[backIndex];
    if (lastSize[backIndex].w != dw || lastSize[backIndex].h != dh) {
        std::memset(base, 0, ScreenW * ScreenH * 4);
        lastSize[backIndex] = {dw, dh};
    }
    const int left = (int(ScreenW)-dw)/2, top = (int(ScreenH)-dh)/2;
    alignas(16) uint32_t row[ScreenW];
    int prior = -1;
    for (int y = 0; y < dh; ++y) {
        if (prior != yMap[y]) {
            prior = yMap[y];
            const auto *source = texture + prior * TexW;
            for (int x = 0; x < dw; ++x) row[x] = source[xMap[x]];
        }
        std::memcpy(base + (top + y) * ScreenW + left, row, dw * 4u);
    }
    scaleUs += unsigned(nowUs() - t);
    render = true;
#endif
}
void __wrap_EndDrawing() {
    {
    UFE_STAGE(Display);
    ++submissions;
#ifdef UFE_REFERENCE
    if (render) {
        const auto t = nowUs();
        SceDisplayFrameBuf frame{sizeof(SceDisplayFrameBuf), buffer[backIndex], ScreenW,
                                  SCE_DISPLAY_PIXELFORMAT_A8B8G8R8, ScreenW, ScreenH};
        int rc = sceDisplaySetFrameBuf(&frame, SCE_DISPLAY_SETBUF_NEXTFRAME);
        if (rc >= 0) {
            swapped = true;
            rc = sceDisplayWaitVblankStart();
        }
        if (rc >= 0) {
            ++shown;
            if (rgbDirty) ++visibleChanges;
            rgbDirty = false;
            backIndex ^= 1u;
            dirty = false;
        } else {
            ++failures;
            ready = false;
        }
        waitUs += unsigned(nowUs() - t);
    }
#else
    if (render && ready) { ++shown; dirty=false; }
#endif
    }
#ifdef UFE_PROFILE_STAGES
    // Count each new guest boundary once, even if the CPU image is unchanged.
    if (window.add(currentTick)) flushStages();
    captureSample(render && ready);
    record(false);
#endif
}

bool __wrap_IsKeyDown(int) { return false; }
bool __wrap_IsGamepadAvailable(int i) {
    if (i) return false;
    packet = readPad();
    return true;
}
static SceCtrlData pad() {
    return packet;
}
const char *__wrap_GetGamepadName(int) { return "SceCtrl"; }
bool __wrap_IsGamepadButtonDown(int i, int button) {
    if (i) return false;
    uint32_t bit = 0;
    switch (button) {
    case GAMEPAD_BUTTON_LEFT_FACE_UP: bit = SCE_CTRL_UP; break;
    case GAMEPAD_BUTTON_LEFT_FACE_DOWN: bit = SCE_CTRL_DOWN; break;
    case GAMEPAD_BUTTON_LEFT_FACE_LEFT: bit = SCE_CTRL_LEFT; break;
    case GAMEPAD_BUTTON_LEFT_FACE_RIGHT: bit = SCE_CTRL_RIGHT; break;
    case GAMEPAD_BUTTON_RIGHT_FACE_UP: bit = SCE_CTRL_TRIANGLE; break;
    case GAMEPAD_BUTTON_RIGHT_FACE_DOWN: bit = SCE_CTRL_CROSS; break;
    case GAMEPAD_BUTTON_RIGHT_FACE_LEFT: bit = SCE_CTRL_SQUARE; break;
    case GAMEPAD_BUTTON_RIGHT_FACE_RIGHT: bit = SCE_CTRL_CIRCLE; break;
    case GAMEPAD_BUTTON_LEFT_TRIGGER_1: bit = SCE_CTRL_LTRIGGER; break;
    case GAMEPAD_BUTTON_RIGHT_TRIGGER_1: bit = SCE_CTRL_RTRIGGER; break;
    case GAMEPAD_BUTTON_MIDDLE_LEFT: bit = SCE_CTRL_SELECT; break;
    case GAMEPAD_BUTTON_MIDDLE_RIGHT: bit = SCE_CTRL_START; break;
    default: return false;
    }
    return (pad().buttons & bit) != 0;
}
float __wrap_GetGamepadAxisMovement(int i, int axis) {
    if (i) return 0.f;
    const auto p = pad();
    switch (axis) {
    case GAMEPAD_AXIS_LEFT_X: return (int(p.lx) - 128) / 128.f;
    case GAMEPAD_AXIS_LEFT_Y: return (int(p.ly) - 128) / 128.f;
    case GAMEPAD_AXIS_RIGHT_X: return (int(p.rx) - 128) / 128.f;
    case GAMEPAD_AXIS_RIGHT_Y: return (int(p.ry) - 128) / 128.f;
    default: return -1.f;
    }
}
} // extern "C"
