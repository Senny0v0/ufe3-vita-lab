"""Inspect a single recorded window in each device stage log, without averaging percentiles."""
import argparse
import csv
from pathlib import Path
import sys

STAGES = ("ee", "vif_vu", "gs", "gxm", "merge", "display")
FIELDS = ("first_tick", "last_tick", "samples", "skipped_ticks", "stage", "median_us", "p95_us")


def window(stream, tick):
    rows = csv.DictReader(stream, delimiter="\t")
    if tuple(rows.fieldnames or ()) != FIELDS:
        raise ValueError("Unexpected stage header")
    match = None
    result = {}
    for row in rows:
        if None in row or None in row.values():
            raise ValueError("Incomplete stage row")
        first, last, count, gaps = key = tuple(int(row[col]) for col in FIELDS[:4])
        if not first <= tick <= last:
            continue
        if not (0 < count <= 60 and gaps >= 0 and count <= last-first+1):
            raise ValueError("Invalid tick window")
        if match is not None and key != match:
            raise ValueError("Overlapping windows")
        match = key
        stage = row["stage"]
        if stage not in STAGES or stage in result:
            raise ValueError("Unknown or repeated stage")
        median, p95 = int(row["median_us"]), int(row["p95_us"])
        if not 0 <= median <= p95:
            raise ValueError("Invalid percentiles")
        result[stage] = (median, p95)
    if not match:
        raise ValueError(f"No window covering tick {tick}")
    if len(result) != len(STAGES):
        raise ValueError("Missing stage in selected window")
    return match, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tick", type=int, required=True)
    parser.add_argument("logs", nargs="+", type=Path)
    options = parser.parse_args()
    for path in options.logs:
        with path.open(encoding="ascii", newline="") as stream:
            (first, last, count, gaps), timings = window(stream, options.tick)
        print(f"{path.name}  ticks {first}-{last}  samples {count}  skipped {gaps}")
        print("stage      median_us      p95_us")
        for name in STAGES:
            median, p95 = timings[name]
            print(f"{name:9s} {median:10d} {p95:11d}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f"stage_report: {exc}")
