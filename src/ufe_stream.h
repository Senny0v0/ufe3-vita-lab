#pragma once

#include <cstdint>
#include <cstring>
#include <vector>

// Fast paths shared by the Vita overlay and the host differential tests.
namespace ufe_stream {
template<class Scalar>
inline void widen4(uint8_t *to, const uint8_t *from, unsigned count) {
    while (count--) {
        Scalar raw[4];
        std::memcpy(raw, from, sizeof raw);
        const uint32_t lanes[4] = {uint32_t(raw[0]), uint32_t(raw[1]),
                                   uint32_t(raw[2]), uint32_t(raw[3])};
        std::memcpy(to, lanes, sizeof lanes);
        to += 16;
        from += sizeof raw;
    }
}

// The VIF parser checks the input byte count before calling. Keep a vector's
// untouched lanes for V2/V3, split a wrap at QW 1024, and leave masked,
// fill, row-accumulating and strided writes to the general decoder.
inline bool unpack(uint8_t *ram, const uint8_t *src, unsigned addr, unsigned count,
                   unsigned vn, unsigned vl, bool usn, bool mask, unsigned mode,
                   unsigned cl, unsigned wl) {
    if (mask || cl != wl || (mode & 3u) == 1 || (mode & 3u) == 2 ||
        !vn || vl == 3 || (vn != 3 && vl != 0))
        return false;
    const unsigned step = ((vn+1)*4) >> vl;
    const auto in = reinterpret_cast<uintptr_t>(src);
    const auto out = reinterpret_cast<uintptr_t>(ram);
    if (in >= out ? in-out < 16384u : out-in < count*step) return false;
    while (count) {
        const unsigned run = count < 1024u-addr ? count : 1024u-addr;
        auto *dst = ram+addr*16;
        if (vl==0 && vn==3) std::memcpy(dst,src,run*16);
        else if (vl==0) {
            for (unsigned n=0; n<run; ++n) {
                if (vn==2) std::memcpy(dst+n*16,src+n*12,12);
                else std::memcpy(dst+n*16,src+n*8,8);
            }
        } else if (vl==1) {
            if (usn) widen4<uint16_t>(dst,src,run);
            else widen4<int16_t>(dst,src,run);
        } else {
            if (usn) widen4<uint8_t>(dst,src,run);
            else widen4<int8_t>(dst,src,run);
        }
        src += run*step;
        count -= run;
        addr = 0;
    }
    return true;
}

// State stays constant within a packed tag. The frontend carries vertices
// 1 and 2 into the next strip triangle. Never reuse across an ADC gap.
template<class Buffer, class Vertex>
inline void extendStrip(Buffer &out, const Vertex &end) {
    const auto first = out[out.size()-2];
    const auto second = out.back();
    out.push_back(first);
    out.push_back(second);
    out.push_back(end);
}

// One retired display vector, two optional CRT inputs and one temporary
// black-frame candidate. The public display pitch is always 640 pixels.
// Readers only touch [0,width) and [0,height). Keep padding zero on a crop.
struct PresentationPool {
    std::vector<uint8_t> spare, candidate, crt1, crt2;

    bool acquire(std::vector<uint8_t> &out, unsigned width, unsigned height) {
        if (!width || !height || width > 640 || height > 512) return false;
        const unsigned bytes = 640*height*4;
        if (out.capacity()<bytes && spare.capacity()>=bytes) out.swap(spare);
        if (out.capacity()<bytes) {
            // Allocate exactly the active rows, avoiding geometric growth.
            std::vector<uint8_t> fresh(bytes);
            out.swap(fresh);
        } else out.resize(bytes);
        if (width!=640) {
            for (unsigned y=0; y<height; ++y)
                std::memset(out.data()+(y*640+width)*4,0,(640-width)*4);
        }
        return true;
    }
    void retire(std::vector<uint8_t> &pixels) noexcept {
        if (pixels.capacity()>=spare.capacity()) spare.swap(pixels);
    }
};

// A replay hit has already matched all 16 KiB of input. Only overwrite
// the contiguous range containing VU stores, including any interior gaps.
struct WrittenRange {
    static constexpr unsigned bytes=16384, block=256;
    unsigned first=0, end=0;
    void record(uint8_t *saved, const uint8_t *before, const uint8_t *after) {
        first=0;
        end=bytes;
        while (first<end && !std::memcmp(before+first,after+first,block)) first+=block;
        while (end>first && !std::memcmp(before+end-block,after+end-block,block)) end-=block;
        if (end>first) std::memcpy(saved+first,after+first,end-first);
    }
    void restore(uint8_t *out, const uint8_t *saved) const {
        if (end>first) std::memcpy(out+first,saved+first,end-first);
    }
};
}