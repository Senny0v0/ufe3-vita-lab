// Host-only regression test for the decision used by the private overlay.
// The words below are synthetic sentinels, never read from a disc.
#include <cstdint>
#include <cstring>
#include <cassert>
#include <cstdio>
#define UFE_GUARD_WORD_0 2100u
#define UFE_GUARD_WORD_1 2101u
#define UFE_GUARD_WORD_2 2102u
#define UFE_GUARD_WORD_3 2103u
#define UFE_GUARD_WORD_4 2104u
#define UFE_GUARD_WORD_5 2105u
#define UFE_GUARD_WORD_6 2106u
#define UFE_GUARD_WORD_7 2107u
#define UFE_GUARD_WORD_8 2108u
#define UFE_GUARD_WORD_9 2109u
namespace intro719 {
#include "intro_guard.inc"
}
using namespace intro719;
static uint8_t memory[0x2000000];
void put(uint32_t address,uint32_t value){ std::memcpy(memory+address,&value,4); }
int main() {
    for(unsigned i=0;i<7;++i) put(caller-8+i*4,2100+i);
    for(unsigned i=0;i<3;++i) put(0x20efd0+i*4,2107+i);
    Call c{caller,0,resume,resume,0x20000,0x20000,0,emptyAlias,0,0x30000,1544,true};
    Prior p{1544,0x20080,0x479e00,0x3ad258};
    put(c.object,emptyAlias); put(p.table+4,p.target); put(c.stack+8,0x20efd8);
    auto call=[&](unsigned slot=4,bool used=false){return examine(c,memory,sizeof(memory),used,p,slot);};
    assert(call()==Decision::once);
    AliasPasses passes;
    assert(!passes.duplicate(c));
    passes.accept(c);
    assert(passes.duplicate(c));
    c.polls=1648;
    assert(!passes.duplicate(c));
    assert(AliasPasses{}.duplicate(c));
    assert(call()==Decision::previous);
    p.reads=c.polls;
    assert(call()==Decision::once);
    assert(call(4,true)==Decision::repeat);
    passes.accept(c);
    assert(passes.duplicate(c));
    ++c.polls;
    assert(!passes.duplicate(c));
    assert(call()==Decision::previous);
    p.reads=c.polls;
    assert(call()==Decision::once);
    ++c.object;
    assert(passes.duplicate(c));
    --c.object;
    passes.accept(c);
    assert(passes.last==1649 && passes.count==2 && passes.duplicate(c));
    c.table=0;
    assert(call()==Decision::untouched);
    c.table=emptyAlias;
    c.polls=p.reads=endPoll;
    assert(call()==Decision::untouched);
    c.polls=p.reads=1544;
    assert(call(4,true)==Decision::repeat);
    assert(call(8)==Decision::translation);
    put(4,1); assert(call()==Decision::callback); put(4,0);
    put(c.stack,c.object); assert(call()==Decision::nextLink); put(c.stack,0);
    ++p.reads; assert(call()==Decision::previous); --p.reads;
    put(c.stack+8,0); assert(call()==Decision::parent); put(c.stack+8,0x20efd8);
    put(0x20efd0,0); assert(call()==Decision::parent);
    c.table=emptyAlias+0x10; put(c.object,c.table); assert(call()==Decision::callback);
    std::puts("PASS synthetic entrance: two distinct passes and rejection cases");
}