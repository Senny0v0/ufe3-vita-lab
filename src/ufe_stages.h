#pragma once
// Per-thread exclusive spans. Cross-thread work can overlap in wall time.
#ifdef UFE_PROFILE_STAGES
#include <atomic>
#include <algorithm>
#include <cstdint>
#ifndef UFE_STAGE_HOST
#include <psp2/kernel/threadmgr.h>
#endif
namespace ufe_stage {
enum Id : unsigned { EE, VIF, GS, Submit, Merge, Display, Count, Idle };
inline std::atomic<uint32_t> totals[Count]{};
inline uint32_t now() {
#ifdef UFE_STAGE_HOST
    extern uint32_t testClock();
    return testClock();
#else
    return uint32_t(sceKernelGetSystemTimeWide());
#endif
}
struct Timer {
    Id active = Idle;
    uint32_t since = 0;
    void split(Id next, uint32_t returned = 0) {
        const auto end = now();
        const auto elapsed = end - since; // short intervals, unsigned wrap is intentional
        if (active < Count) totals[active].fetch_add(elapsed - std::min(returned,elapsed),
                                                     std::memory_order_relaxed);
        active = next;
        since = end;
    }
};
inline thread_local Timer local;
struct Scope {
    const Id parent;
    bool changed;
    explicit Scope(Id id) : parent(local.active), changed(id != parent) {
        if (changed) local.split(id);
    }
    // Attribute the compositing portion of a synchronous mailbox call to display.
    void finish(uint32_t displayUs = 0) {
        if (!changed) return;
        local.split(parent,displayUs);
        if (displayUs) totals[Display].fetch_add(displayUs,std::memory_order_relaxed);
        changed = false;
    }
    ~Scope() { finish(); }
};
struct Window {
    static constexpr unsigned capacity = 60;
    uint32_t samples[Count][capacity]{};
    unsigned count = 0, first = 0, last = 0, gaps = 0;
    bool add(unsigned tick) {
        if (!tick || tick == last || count == capacity) return false;
        if (!count) first = tick;
        if (last && tick > last) gaps += tick - last - 1;
        last = tick;
        for (unsigned i=0; i<Count; ++i)
            samples[i][count] = totals[i].exchange(0, std::memory_order_relaxed);
        return ++count == capacity;
    }
    void stats(unsigned i, uint32_t &median, uint32_t &p95) {
        if (!count) { median = p95 = 0; return; }
        auto *row = samples[i];
        std::sort(row,row+count);
        median = uint32_t((uint64_t(row[(count-1)/2])+row[count/2])/2);
        p95 = row[(count*95+99)/100-1];
    }
    void reset() { count = gaps = 0; }
};
}
#define UFE_STAGE_(id,n) ufe_stage::Scope ufeScope##n(ufe_stage::id)
#define UFE_STAGE_IMPL(id,n) UFE_STAGE_(id,n)
#define UFE_STAGE(id) UFE_STAGE_IMPL(id,__LINE__)
#define UFE_CHECKPOINT() ufe_stage::local.split(ufe_stage::local.active)
#else
#define UFE_STAGE(id) ((void)0)
#define UFE_CHECKPOINT() ((void)0)
#endif
