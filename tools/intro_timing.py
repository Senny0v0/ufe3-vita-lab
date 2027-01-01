"""Recalculate three separate 02.20 measurements from elapsed times.

ENTRANCE_US contains 60 intervals between 61 visible PS Vita updates.
The earlier device window and two capped Vita3K runs have aggregate data only.
No on-device fight speed was measured.
"""
from math import ceil
from statistics import median


PRE_3D_MS = 105024 - 100032
PRE_3D_UPDATES = 736 - 654
CAPPED_FIGHT_US = (134428396, 135595904)  # 128 steps per run, [1668, 1796)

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
    print(f"PS Vita 02.20 | before first 3D draw | {PRE_3D_UPDATES} updates in "
          f"{PRE_3D_MS / 1000:.3f} s | {PRE_3D_UPDATES * 1000 / PRE_3D_MS:.3f} updates/s")
    result = summarize(ENTRANCE_US)
    print("PS Vita 02.20 | 3D entrance only")
    print("{updates} updates in {seconds:.6f} s | {updates_per_second:.3f} updates/s".format(**result))
    print("Median {median_ms:.3f} ms | P95 {p95_ms:.3f} ms".format(**result))
    for i, us in enumerate(CAPPED_FIGHT_US, 1):
        print(f"Capped Vita3K 02.20 | fight run {i} | 128 steps in {us / 1e6:.6f} s | "
              f"{128e6 / us:.3f} steps/s")
