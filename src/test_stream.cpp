// Differential tests for the VIF, strip, display and VU replay shortcuts.
#include "ufe_stream.h"
#include <array>
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <random>

using namespace ufe_stream;
using Ram = std::array<uint8_t,16384>;
int main() {
    std::mt19937 rng(2525);
    Ram initial{}, src{}, saved{};
    for (auto &x:initial) x=uint8_t(rng());
    for (auto &x:src) x=uint8_t(rng());
    unsigned cases=0;
    for (unsigned vn=0;vn<4;++vn)
    for (unsigned vl=0;vl<4;++vl)
    for (unsigned sign=0;sign<2;++sign)
    for (unsigned base : {0u,769u,1022u,1023u})
    for (unsigned count : {1u,2u,17u,256u}) {
        Ram got=initial, want=initial;
        const uint8_t *p=src.data()+1;
        const bool done=unpack(got.data(),p,base,count,vn,vl,sign,false,0,4,4);
        if (!done) {
            assert(!(vn && vl==0) && !(vn==3 && vl<3));
            assert(got==initial);
            continue;
        }
        ++cases;
        const unsigned bytes=4u>>vl;
        for(unsigned i=0;i<count;++i)
        for(unsigned c=0;c<=vn;++c) {
            uint32_t val=0;
            for(unsigned j=0;j<bytes;++j) val |= uint32_t(*p++)<<(8*j);
            if (!sign && bytes<4 && (val & (1u<<(8*bytes-1))))
                val |= ~0u<<(8*bytes);
            std::memcpy(want.data()+((base+i)&1023u)*16+c*4,&val,4);
        }
        assert(got==want);
    }
    Ram buf=initial;
    for (unsigned mode:{1u,2u})
        assert(!unpack(buf.data(),src.data(),0,4,3,0,false,false,mode,1,1));
    assert(!unpack(buf.data(),src.data(),0,4,3,0,false,true,0,1,1));
    assert(!unpack(buf.data(),src.data(),0,4,3,0,false,false,0,2,1));
    assert(!unpack(buf.data(),src.data(),0,4,3,0,false,false,0,1,2));
    assert(!unpack(buf.data(),buf.data()+1,0,4,3,0,false,false,0,1,1));
    assert(buf==initial);
    WrittenRange span;
    for(unsigned n=0;n<400;++n) {
        Ram result=initial, actual=initial;
        for(unsigned j=0;j<n%13;++j) result[rng()%result.size()]^=uint8_t(rng());
        if(n==1) result.front()^=1;
        if(n==2) result.back()^=1;
        span.record(saved.data(),initial.data(),result.data());
        span.restore(actual.data(),saved.data());
        assert(actual==result && span.first<=span.end && span.end<=actual.size());
    }
    std::vector<unsigned> faces{0,1,2};
    for(unsigned i=3;i<400;++i) {
        extendStrip(faces,i);
        const auto k=faces.size()-3;
        assert(faces[k]==i-2 && faces[k+1]==i-1 && faces[k+2]==i);
    }
    PresentationPool pool;
    std::vector<uint8_t> current;
    const uint8_t *buffers[2]={};
    for(int i=0;i<1000;++i) {
        std::vector<uint8_t> next;
        assert(pool.acquire(next,640,224));
        assert(next.size()==560*1024 && next.data()!=current.data());
        if(i<2) buffers[i]=next.data();
        else assert(next.data()==buffers[i%2]);
        next[0]=uint8_t(i);
        if(i) assert(current[0]==uint8_t(i-1));
        pool.retire(current);
        current.swap(next);
    }
    assert(pool.acquire(pool.crt1,640,512));
    assert(pool.acquire(pool.crt2,640,224));
    assert(pool.acquire(pool.candidate,640,224));
    assert(pool.crt1.size()==640*512*4 && pool.crt2.data()!=pool.candidate.data());
    std::fill(current.begin(),current.end(),0xff);
    assert(pool.acquire(current,320,224));
    for(unsigned y=0;y<224;++y) assert(!current[y*640*4+320*4]);
    assert(!pool.acquire(current,641,224) && !pool.acquire(current,640,513));
    std::printf("PASS: %u UNPACK cases, 400 VU restores, 397 strip joins, 1000 buffer swaps\n",cases);
}