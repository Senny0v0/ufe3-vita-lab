"""Recalculate the 02.20 PS Vita entrance summary using only elapsed intervals.

Each value is the time between two consecutive visible updates in microseconds.
There are 61 display boundaries, giving 60 intervals. No absolute timestamps,
addresses or device identifiers are included. This is not a battle benchmark.
"""
from math import ceil
from statistics import median


ENTRANCE_US = (
    467192, 450389, 467141, 467121, 483817, 450460, 467135, 467122, 467145, 450451,
    467126, 483813, 467130, 450452, 450455, 467130, 467136, 467193, 450445, 467102,
    467102, 450534, 483739, 467138, 467134, 467129, 467131, 467132, 467138, 450450,
    467124, 433772, 467141, 483813, 450450, 467139, 467127, 467185, 433719, 450452,
    467145, 450449, 467117, 433775, 467132, 467126, 450501, 450451, 450400, 467137,
    467126, 450453, 467129, 450452, 450453, 467143, 467127, 467131, 450449, 450452,
)


def summarize(gaps):
    values = sorted(gaps)
    if not values or any(type(x) is not int or x <= 0 for x in values):
        raise ValueError("Expected positive integer intervals in microseconds")
    span = sum(values)
    return {
        "updates": len(values),
        "seconds": span / 1_000_000,
        "updates_per_second": len(values) * 1_000_000 / span,
        "median_ms": median(values) / 1_000,
        "p95_ms": values[ceil(0.95 * len(values)) - 1] / 1_000,
    }


if __name__ == "__main__":
    result = summarize(ENTRANCE_US)
    print("PS Vita 02.20 | 3D entrance only")
    print("{updates} updates in {seconds:.6f} s | {updates_per_second:.3f} updates/s".format(**result))
    print("Median {median_ms:.3f} ms | P95 {p95_ms:.3f} ms".format(**result))
