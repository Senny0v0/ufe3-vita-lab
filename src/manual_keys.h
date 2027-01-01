#pragma once
#include <atomic>
#include <cstdint>

// One display-thread producer. The pad stub serializes consumers. Bits
// 0..15 carry current SceCtrl buttons, 16..31 unconsumed rising edges.
// Coalesce repeated taps before the next read. Do not queue seconds of
// input on a slow game. A new opposite direction supersedes the old tap.
class ManualKeys {
    static constexpr uint32_t digital = 0xf3f9u;
    static constexpr uint32_t exitMask = 0x0309u;
    std::atomic<uint32_t> packet{0}, rescues{0};
    uint32_t since=0;
    bool chord=false;
    uint64_t tick=~uint64_t(0);
    uint16_t previous=0;
public:
    static constexpr uint16_t mapped = 0xfcf9u;
    bool sample(uint32_t raw, bool valid, bool enabled, uint32_t ms) noexcept {
        raw=valid ? raw&digital : 0;
        if ((raw&exitMask)==exitMask) {
            packet.store(0, std::memory_order_release);
            if (!chord) since=ms;
            chord=true;
            return (ms-since)>=2000u;
        }
        chord=false;
        if (!valid || !enabled) {
            packet.store(0, std::memory_order_release);
            return false;
        }
        uint32_t old=packet.load(std::memory_order_relaxed);
        for (;;) {
            const uint32_t rising=raw&~old;
            uint32_t taps=old>>16;
            if (rising&0x50u) taps&=~0x50u;
            if (rising&0xa0u) taps&=~0xa0u;
            const uint32_t next=raw|((taps|rising)<<16);
            if (packet.compare_exchange_weak(old,next,std::memory_order_release,
                                             std::memory_order_relaxed)) return false;
        }
    }
    uint16_t read(uint64_t now, uint16_t state) noexcept {
        if (tick!=now) {
            tick=now;
            const uint32_t value=packet.fetch_and(0xffffu,std::memory_order_acquire);
            const uint32_t live=value&0xffffu, taps=value>>16;
            if (taps&~live) rescues.fetch_add(1,std::memory_order_relaxed);
            const uint32_t raw=live|taps;
            previous=uint16_t((raw&0xf0f9u)|((raw&0x300u)<<2u));
        }
        // Preserve virtual L2/R2/L3/R3 and all analog axes.
        return uint16_t((state|mapped)&~previous);
    }
    uint32_t saved() const noexcept {return rescues.load(std::memory_order_relaxed);}
};
