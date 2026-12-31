"""Specialize the FIFO VU1 AOT emitter to retire flags only at consumers.

A pair with no branch and no Q/MAC/status consumers does not need to
poll the scoreboard. Keep all issue times. A full queue forces retirement
before inserting another flag, and WAITQ / the program epilogue still
finish pending work. This module contains no game code or data.
"""
import re
def specialize(source):
    def change(old,new):
        nonlocal source
        if source.count(old)!=1:
            raise ValueError(('Unrecognized FIFO emitter', old[:60], source.count(old)))
        source=source.replace(old,new)
    change('        unsigned head = 0u;', '''        unsigned head = 0u;
        uint64_t bypassPair = ~uint64_t{0};''')
    change('''        if (t.nfl) commitFlags(t, t.cyc);
        if (t.qValid && t.qReady <= t.cyc) commitQ(t);
        t.bkReg = t.bkNext; t.bkVal = t.bkNextVal; t.bkNext = -1;''',
'''        // Commit simultaneous flags before Q. A later FSSET can
        // overwrite sticky DIV flags, so never reorder separate cycles.
        if (t.qValid && t.qReady <= t.cyc) {
            if (t.nfl) commitFlags(t, t.qReady);
            commitQ(t);
        }
        if (t.nfl) commitFlags(t, t.cyc);''')
    change('#define BK(r, old) (t.bkNext = (r), t.bkNextVal = (old))',
           '#define BK(r, old) (t.bkNext = (r), t.bkNextVal = (old), t.bypassPair = t.n + 1u)')
    for flag in ('flagFmac','flagFsset'):
        line=next(q for q in source.splitlines() if 'inline void '+flag+'(' in q)
        assert line.count('if (t.nfl < 8)')==1
        change(line,line.replace('if (t.nfl < 8)', 'if (t.nfl == 8) pairBegin(t); if (t.nfl < 8)'))
    pairs=re.compile(r'^L_[a-f0-9]{4}:\n    pairBegin\(t\);\n.*?(?=^L_[a-f0-9]{4}:|^done:)',re.M|re.S)
    observe=re.compile(r'\bs\.(?:q|status|mac)\b|\b(?:opDiv|opSqrt|opRsqrt|waitQ)\(|env\.kick\(')
    def lower(m):
        pair=m[0]
        if pair.count('++t.n; ++t.cyc;')!=1:
            raise ValueError('Missing VU1 pair count')
        pre=''
        if observe.search(pair):
            pre+='    pairBegin(t);\n'
        elif 'g_vu1AotTraceHook' in pair:
            # Keep the debug trace equivalent even in pairs without reads.
            assert pair.count('if (g_vu1AotTraceHook) { s.cycles')==1
            pair=pair.replace('if (g_vu1AotTraceHook) { s.cycles',
                              'if (g_vu1AotTraceHook) { pairBegin(t); s.cycles')
        if 'BV(' in pair:
            pre+='    t.bkReg = t.bypassPair == t.n ? t.bkNext : -1; t.bkVal = t.bkNextVal;\n'
        return pair.replace('    pairBegin(t);\n',pre,1)
    expected=source.count('    pairBegin(t);\n')
    source,count=pairs.subn(lower,source)
    if not count or count!=expected or count%2048:
        raise ValueError(('Incomplete VU1 lowering',count,expected))
    return source
