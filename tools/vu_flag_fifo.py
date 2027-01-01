"""Specialize the generated VU helper functions. Never modify a guest instruction."""
def fifo(source):
    def change(old,new,n=1):
        nonlocal source
        if source.count(old)!=n:
            raise ValueError(('Unexpected VU1 generator output',source.count(old),old[:54]))
        source=source.replace(old,new)
    # All flags enter at the current cycle plus four. WAITQ can move
    # time forward but never backwards. Due entries are a FIFO prefix.
    change('        int32_t bkNextVal;','        int32_t bkNextVal;\n        unsigned head = 0u;')
    change('''        int keep = 0;
        for (int k = 0; k < t.nfl; ++k)
        {
            FlagEntry &f = t.fl[k];
            if (f.ready <= upTo)
            {''','''        while (t.nfl)
        {
            const FlagEntry &f = t.fl[t.head];
            if (f.ready > upTo) return;
            {''')
    change('''            else
                t.fl[keep++] = f;
        }
        t.nfl = keep;''','''            t.head=(t.head+1u)&7u;
            --t.nfl;
        }''')
    change('t.fl[t.nfl++] = {t.cyc + 4,','t.fl[(t.head+unsigned(t.nfl++))&7u] = {t.cyc + 4,',2)
    change('for (int k = 0; k < t.nfl; ++k) next = t.fl[k].ready < next ? t.fl[k].ready : next;',
           'if (t.nfl && t.fl[t.head].ready < next) next=t.fl[t.head].ready;')
    if 't.fl[k]' in source or 'keep++' in source:raise ValueError('Stale linear queue indexing')
    # Spread Z/S/U/O bits to bit 0 of four nibbles then multiply
    # by the single-bit lane mask. Equivalent for every flag and lane.
    lut=[sum(((i>>j)&1)<<(4*j) for j in range(4)) for i in range(16)]
    change('return ((lf & 1u) ? lane : 0u) | ((lf & 2u) ? lane << 4 : 0u) | ((lf & 4u) ? lane << 8 : 0u) | ((lf & 8u) ? lane << 12 : 0u);',
           'static constexpr uint16_t tab[]={'+','.join(hex(z) for z in lut)+'};\n        return tab[lf&15u]*lane;')
    return source
