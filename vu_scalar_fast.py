"""Specialize only the scalar operand, FMAC result and lane-mask helpers after vu_fold."""
from hashlib import sha256

# The emitter is part of the local build. Refuse to silently rewrite a changed
# implementation. vu_flag_fifo has already replaced the original mask ORs by a LUT.
_EXPECTED = "68c12ee5caa98ebe8aa8c1109c5f9a3a1552befc780c13eaae8329a55ae78441"
_START = "    inline float N(float v)"
_END = "    inline float vmax("
_FAST = """    inline float N(float v)
    {
        // Discard the sign. Biased exponents 1..254 form one unsigned interval.
        // Keep the common case in the FP register. Do not force inlining.
        const uint32_t bits = I(v), m = bits << 1u;
        if (m - 0x01000000u < 0xFE000000u) [[likely]] return v;
        return F((bits & 0x80000000u) | (m < 0x01000000u ? 0u : 0x7F7FFFFFu));
    }
    inline float R(float v, uint32_t &lf)
    {
        const uint32_t bits = I(v), m = bits << 1u;
        const uint32_t sign = bits & 0x80000000u;
        lf = sign >> 30u;
        if (m - 0x01000000u < 0xFE000000u) [[likely]] return v;
        if (m < 0x01000000u) {
            // Signed zero raises Z only. A nonzero subnormal also raises U.
            lf |= m ? 5u : 1u;
            return F(sign);
        }
        lf |= 8u;
        return F(sign | 0x7F7FFFFFu);
    }
    inline uint32_t macBits(uint32_t lf, uint32_t lane)
    {
        // Split the two 2-bit groups, then spread each pair into nibbles.
        const uint32_t groups = ((lf & 15u) * 65u) & 0x303u;
        return ((groups * 9u) & 0x1111u) * lane;
    }
"""


def optimize(source):
    """Return the same generated unit, changing precisely three known functions."""
    if source.count(_START) != 1 or source.count(_END) != 1 or "uint32_t sticky = 0u;" not in source:
        raise ValueError("Expected one VU1 helper block after FIFO, events and fold")
    start = source.index(_START)
    end = source.index(_END, start)
    if sha256(source[start:end].encode("utf8")).hexdigest() != _EXPECTED:
        raise ValueError("Unexpected VU1 scalar functions or repeated optimization")
    return source[:start] + _FAST + source[end:]
