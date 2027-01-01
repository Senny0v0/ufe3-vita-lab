// Exercise the actual FIFO and GPU mailbox with a synthetic consumer.
// Drop every seventh notification, coalesce signals and alternate rounding modes.
#include <atomic>
#include <condition_variable>
#include <cassert>
#include <chrono>
#include <thread>
#include <array>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cfenv>
#include <mutex>
#define TEST_WORKER720
struct Sema {std::mutex mutex;std::condition_variable signal;int ready=0;};
std::array<Sema,16> sems;
int nextId=0;
bool unavailable=false;
std::atomic<unsigned> attempts{0};
int sceKernelCreateSema(const char*,int,int,int,void*){return unavailable?-1:nextId++;}
int sceKernelDeleteSema(int){return 0;}
int sceKernelSignalSema(int id,int){
    auto& e=sems.at(id);
    if(++attempts%7==0)return -5;
    std::lock_guard<std::mutex> lock(e.mutex);
    if(e.ready)return -6;
    e.ready=1;e.signal.notify_one();return 0;
}
int sceKernelWaitSema(int id,int,unsigned* micro){
    auto& e=sems.at(id);
    std::unique_lock<std::mutex> lock(e.mutex);
    if(!e.signal.wait_for(lock,std::chrono::microseconds(*micro),[&]{return e.ready;})){
        *micro=0;return -1;
    }
    e.ready=0;return 0;
}
void sceKernelDelayThread(unsigned t){std::this_thread::sleep_for(std::chrono::microseconds(t));}
namespace load718 {enum Role {raster};inline void bind(Role){}}
#include "runtime/gs/gs_path1_queue.h"
struct Stats {unsigned expected=0;};
static void sink(void* context,const uint8_t* p,uint32_t n){
    auto& seen=*static_cast<Stats*>(context);
    uint32_t sample,mode;
    memcpy(&sample,p+16,4);memcpy(&mode,p+20,4);
    assert(n==32 && sample==seen.expected && int(mode)==std::fegetround());
    if(sample%193==0)std::this_thread::yield();
    ++seen.expected;
}
static void fifo(unsigned loops){
    Stats seen{};
    unsigned sent=0;
    const auto save=std::fegetround();
    gs_stream::Session session(&seen,&seen,sink);
    std::array<uint64_t,4> tag{(uint64_t(1)<<60)|1u,1u,0u,0u};
    auto* p=reinterpret_cast<uint8_t*>(tag.data());
    for(unsigned cycle=0;cycle<loops;++cycle){
        {
            gs_stream::Window w;
            for(unsigned i=0;i<(cycle*43u)%400u+2u;++i){
                if(i==135u){gs_stream::Window inner;assert(seen.expected==sent);}
                const int mode=(i/41u)%2u?FE_TOWARDZERO:FE_TONEAREST;
                assert(std::fesetround(mode)==0);
                memcpy(p+16,&sent,4);memcpy(p+20,&mode,4);
                assert(gs_stream::Session::submit(&seen,true,p,32));
                tag[2]=0xccccccccccccccccull;
                ++sent;
                if(i==73u){
                    assert(!gs_stream::Session::submit(&seen,false,p,32));
                    assert(seen.expected==sent);
                }
            }
        }
        assert(seen.expected==sent);
    }
    assert(!gs_stream::Session::submit(&seen,true,p,32));
    assert(std::fesetround(save)==0);
    std::printf("FIFO ordered %u packets, no loss, modes and barriers intact\n",sent);
}
static void mailbox(unsigned jobs){
    worker720::GxmJob q;
    unsigned tag=0,answer=0,count=0;
    std::thread worker([&]{
        q.initialize(0);
        while(q.take()){
            ++count;
            assert(tag==count);
            answer=tag^0x736574u;
            if(count%11==0)std::this_thread::yield();
            q.completed(tag%5==0?-4:0);
        }
    });
    assert(q.startup()==0);
    for(unsigned i=1;i<=jobs;i++){
        tag=i;
        assert(q.submit()==(i%5==0?-4:0));
        assert(answer==(i^0x736574u));
    }
    q.finish();
    worker.join();
    assert(count==jobs);
    std::printf("mailbox %u acknowledged replies, result codes preserved\n",count);
}
int main(){
    using namespace worker720;
    fifo(60);mailbox(180);
    assert(missed.load()>0 && retried.load()>0);
    unavailable=true;
    fifo(10);mailbox(30);
    assert(fallback.load()==4);
    std::printf("PASS 720: %u signals attempted, %u dropped/coalesced, %u recovered timeouts, %u unavailable events\n",
        attempts.load(),missed.load(),retried.load(),fallback.load());
}
