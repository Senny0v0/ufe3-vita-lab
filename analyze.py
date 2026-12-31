"""Recalculate the supplied frame-time tables with the Python standard library."""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

HEADER = "series,run,variant,tick,us,rgb_changed,slot,flags".split(",")
BASE = {1: 688, 2: 700}
START, END, SHORT = 1668, 1796, 1779


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_runs(stream):
    table = csv.reader(stream)
    require(next(table, []) == HEADER, "Bad header")
    groups = defaultdict(list)
    for line, row in enumerate(table, 2):
        require(len(row) == len(HEADER) and all(s.isascii() and s.isdecimal() for s in row),
                f"Bad numeric row at line {line}")
        series, run, variant, tick, us, rgb, slot, flags = map(int, row)
        require(series in BASE and run > 0 and 0 <= flags < 8, f"Invalid metadata at line {line}")
        require(rgb in (0, 1) and bool(rgb) == bool(slot), f"Bad RGB event at line {line}")
        groups[series, run].append((tick, us, slot, variant, flags))
    require(groups, "Empty table")
    for key, events in groups.items():
        require([r[0] for r in events] == list(range(START, END + 1)),
                f"Missing, duplicated or shuffled ticks in {key}")
        require(len({r[3:] for r in events}) == 1, f"Mixed run metadata in {key}")
        require(events[0][1] == 0 and events[-1][2] == 0, f"Bad boundary in {key}")
        require(all(a[1] < b[1] for a, b in zip(events, events[1:])), f"Bad timing in {key}")
        slots = [r[2] for r in events if r[2]]
        require(slots and sorted(set(slots)) == list(range(1, len(set(slots)) + 1))
                and slots == sorted(slots), f"Bad slot order in {key}")
    return groups


def measure(events, end=END):
    # Last RGB change wins when two guest steps reach the same display slot.
    stop = end - START
    times = list({slot: us for _, us, slot, _, _ in events[:stop] if slot}.values())
    seconds = events[stop][1] / 1_000_000
    gaps = sorted(b - a for a, b in zip(times, times[1:]))
    require(gaps and seconds > 0, "Need at least two changed images")
    p95 = gaps[(95 * len(gaps) - 1) // 100] / 1000
    return dict(fps=len(times) / seconds, ticks=stop / seconds, ms95=p95, seconds=seconds)


def summarize(groups):
    by_variant = defaultdict(list)
    for (series, _), events in groups.items():
        stats = measure(events)
        stats["common"] = measure(events, SHORT)["fps"]
        by_variant[series, events[0][3]].append(stats)
    for (series, variant), runs in sorted(by_variant.items()):
        controls = by_variant.get((series, BASE[series]))
        require(controls, f"No control in series {series}")
        stats = {k: median(r[k] for r in runs) for k in runs[0]}
        fps = [r["fps"] for r in runs]
        stats.update(n=len(runs), low=min(fps), high=max(fps))
        for k in ("fps", "common"):
            stats[k + "_pct"] = 100 * (stats[k] / median(r[k] for r in controls) - 1)
        yield series, variant, stats


def main():
    with Path(__file__).with_name("battle.csv").open(encoding="ascii", newline="") as f:
        groups = read_runs(f)
    print("Set Build  n    FPS    min    max    delta   111-step delta   P95 ms  steps/s  seconds")
    for group, variant, r in summarize(groups):
        print(f"{group:3} {variant:5} {r['n']:2} {r['fps']:6.3f} {r['low']:6.3f} {r['high']:6.3f}"
              f" {r['fps_pct']:+7.2f}% {r['common_pct']:+14.2f}% {r['ms95']:8.1f}"
              f" {r['ticks']:8.3f} {r['seconds']:8.2f}")


if __name__ == "__main__":
    main()
