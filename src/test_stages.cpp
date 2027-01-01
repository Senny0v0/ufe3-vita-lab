// Deterministic timer tests using the same accounting as the device build.
#define UFE_PROFILE_STAGES
#define UFE_STAGE_HOST
#include "ufe_stages.h"
#include "ufe_bands.h"
#include <vector>
#include <cstring>
#include <cassert>
#include <cstdio>
#include <thread>

namespace ufe_stage {
thread_local uint32_t clockUs = 0;
uint32_t testClock() { return clockUs; }
}
static void checkBands() {
    constexpr unsigned bytes = UFE_ROW_BYTES * 512;
    std::vector<uint8_t> image(bytes), shadow(bytes), uploads[3];
    uint32_t masks[3] = {~0u,~0u,~0u};
    for (auto &slot : uploads) slot.assign(bytes,0xc3);
    unsigned prev = 0;
    for (unsigned i=0; i<300; ++i) {
        unsigned height = i<100 ? 224 : i<200 ? 512 : 225;
        unsigned size = height*UFE_ROW_BYTES;
        if (i%5==1) ++image[size-1]; // top bit or a partial last band
        if (i%17==0) ++image[0];
        if (i%13==0) ++image[(i*389u)%size];
        uint32_t mask = ufe_stage_bands(shadow.data(),image.data(),height);
        assert(!std::memcmp(image.data(),shadow.data(),size));
        if (prev!=height) mask=~0u;
        prev=height;
        for(auto &m : masks) m|=mask;
        unsigned index=i%3;
        unsigned n=ufe_upload_bands(uploads[index].data(),shadow.data(),height,masks[index]);
        assert(n<=size && (n==0)==(masks[index]==0));
        if (i==0 || i==100 || i==200) assert(n==size);
        masks[index]=0;
        assert(!std::memcmp(uploads[index].data(),image.data(),size));
    }
    assert(ufe_upload_bands(nullptr,nullptr,512,0)==0);
    std::puts("PASS UI: 300 sparse frames, three slots, resize and 32-bit mask boundary");
}
int main() {
    checkBands();
    using namespace ufe_stage;
    Window w;
    clockUs = UINT32_MAX - 10;
    {
        UFE_STAGE(EE);
        clockUs += 8;
        {
            UFE_STAGE(VIF);
            clockUs += 9;
            { UFE_STAGE(VIF); clockUs += 5; }
            { UFE_STAGE(GS); clockUs += 12; }
        }
        { UFE_STAGE(Idle); clockUs += 1000; }
        clockUs += 3;
    }
    std::thread raster([] { UFE_STAGE(GS); clockUs += 6; });
    raster.join();
    {
        UFE_STAGE(Display);
        clockUs += 4;
        Scope job(Submit);
        clockUs += 90;
        job.finish(23);
        clockUs += 3;
    }
    assert(!w.add(0));
    assert(!w.add(1) && w.count==1);
    assert(!w.add(1) && w.count==1);
    const uint32_t expected[] = {11,14,18,67,0,30};
    for(unsigned i=0; i<Count; ++i) {
        assert(w.samples[i][0]==expected[i]);
        assert(totals[i]==0);
    }
    w.reset();
    for (unsigned i=1; i<=60; ++i) {
        totals[Merge]=2*i;
        bool full = w.add(i+2);
        assert(full==(i==60));
    }
    uint32_t median,p95;
    w.stats(Merge,median,p95);
    assert(w.gaps==1 && median==61 && p95==114);
    w.reset();
    totals[GS]=73;
    w.add(63);
    w.stats(GS,median,p95);
    assert(median==73 && p95==73 && !w.gaps);
    std::puts("PASS stages: nesting, idle, wrap, worker time, mailbox split, skipped ticks, median and P95");
}
