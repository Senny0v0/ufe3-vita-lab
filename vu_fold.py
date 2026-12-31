"""Compact VU FMAC retirement and constant-scale conversions in generated code.

Apply after FIFO + events. No code, program IDs or scene conditions live here.
An FMAC has a transient result (MAC + current status) and sticky status bits.
If no observer can see the former before another FMAC retires, accumulate
only the sticky bits into the following issue. A dynamic entry into any label
starts with an empty deferred mask. Branch delay slots always form a fence.
"""
import re
PAIRS=re.compile(r'^L_([a-f0-9]{4}):\n.*?(?=^L_[a-f0-9]{4}:|^done:)',re.M|re.S)
FMAC='flagFmac(t, mac, st);'
READ=re.compile(r'\bs\.(?:status|mac)\b|\bwaitQ\(|env\.kick\(')
FENCE=re.compile(r'goto |flagFsset\(|unsupported pair')
LANE=re.compile(r'U\[(\d)\] = R\(U\[\1\], lf\); mac \|= macBits\(lf, (\d)\); st \|= lf;')

def can_fold(blocks,i):
    if FMAC not in blocks[i] or FENCE.search(blocks[i]):
        return False
    # First possible observer is 4 cycles later. A WAITQ can advance the
    # clock before that, so conservatively reject all intervening waits.
    n=len(blocks)
    for j in range(i+1,min(i+17,n-3)):
        if 'waitQ(' in blocks[j]:return False
        if FMAC in blocks[j]:
            # At j+4, both events have retired. Stop across all possible
            # branches and reads prior to that. FSSET in pair j would issue
            # *after* its upper FMAC. Treat that case as a fence as well.
            for k in range(i+1,j+4):
                if 'goto ' in blocks[k] or 'unsupported pair' in blocks[k]:
                    return False
                if k<=j and 'flagFsset(' in blocks[k]:return False
                if 'waitQ(' in blocks[k] or (k>=i+4 and READ.search(blocks[k])):
                    return False
            return True
        if FENCE.search(blocks[j]):return False
    return False

def fold(source):
    def change(before,after):
        nonlocal source
        if source.count(before)!=1: raise ValueError(('Unexpected VU1 helper',before[:54]))
        source=source.replace(before,after)
    change('        unsigned head = 0u;','        unsigned head = 0u;\n        uint32_t sticky = 0u;')
    change('(t.s.status & 0xFF0u) | cur | (cur << 6);',
           '(t.s.status & 0xFF0u) | cur | (cur << 6) | (f.st & 0x3c0u);')
    change('{t.cyc + 4, true, mac, st, 0}; }',
           '{t.cyc + 4, true, mac, st | (t.sticky << 6), 0}; t.sticky=0; }')
    change('''        const double x = static_cast<double>(v) * static_cast<double>(scale);
        if (x >= static_cast<double>(std::numeric_limits<int32_t>::max())) return std::numeric_limits<int32_t>::max();
        if (x <= static_cast<double>(std::numeric_limits<int32_t>::min())) return std::numeric_limits<int32_t>::min();
        return static_cast<int32_t>(x);''',
'''        // Each scale is an exact power of two. No single-precision
        // value lies strictly between INT_MAX and +2^31.
        const float limit = 2147483648.f / scale;
        if (v >= limit) return std::numeric_limits<int32_t>::max();
        if (v <= -limit) return std::numeric_limits<int32_t>::min();
        return static_cast<int32_t>(v * scale);''')
    trace='g_vu1AotTraceHook' in source
    total=0
    folded=0
    chunks=[]
    cursor=0
    matches=list(PAIRS.finditer(source))
    if not matches or len(matches)%2048:raise ValueError('Partial VU program')
    for start in range(0,len(matches),2048):
        unit=matches[start:start+2048]
        blocks=[m[0] for m in unit]
        for i,m in enumerate(unit):
            if int(m[1],16)!=8*i or m[0].count('++t.n; ++t.cyc;')!=1:
                raise ValueError(('Unexpected instruction',i))
            b=blocks[i]
            total+=b.count(FMAC)
            if can_fold(blocks,i):
                begin=b.index('{ uint32_t mac = 0, st = 0, lf;')
                end=b.index(FMAC)+len(FMAC)+2
                std=b[begin:end]
                slim,c=LANE.subn(r'U[\1] = R(U[\1], lf); st |= lf;',std)
                if not c or 'macBits' in slim or not std.endswith('}'):
                    raise ValueError('Unrecognized FMAC lowering')
                slim=slim.replace('mac = 0, st','st').replace(FMAC,'t.sticky |= st;')
                if trace:slim='if (g_vu1AotTraceHook) '+std+' else '+slim
                b=b[:begin]+slim+b[end:]
                folded+=1
            chunks.extend((source[cursor:m.start()],b))
            cursor=m.end()
    chunks.append(source[cursor:])
    if not folded or folded>=total:raise ValueError((folded,total))
    return ''.join(chunks)
