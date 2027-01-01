"""Check one private native v2 run. A clean process exit alone is insufficient."""
import argparse
import csv
from pathlib import Path
import re
import sys

BEGIN, END = 1668, 1796
HEADER = ("us", "tick", "scene", "queued", "vblank_at_submit", "unused")


def completion(lines):
    markers = {}
    for line in lines:
        match = re.fullmatch(r"(.+)-([0-9a-fA-F]{8})", line.strip())
        if not match:
            raise ValueError("Malformed marker list")
        key, word = match.groups()
        if key.startswith(("ee-throw-", "ee-missing-", "gxm-abort-", "gxm-draw-error",
                           "intro-null-repeat", "intro-rejected-", "intro-no-progress", "manual-exit-chord")):
            raise ValueError(f"Abnormal stop marker {key}")
        if key in markers:
            raise ValueError(f"Ambiguous marker {key}")
        markers[key] = int(word, 16)
    for key, expected in {"gxm-v2-init": 0, "gxm-healthy": 1, "gxm-fight-ticks": END-BEGIN,
                          "run-scheduler-returned": 0, "run-worker-joined": 0,
                          "run-returned": 0, "sync720-signal-errors": 0}.items():
        if markers.get(key) != expected:
            raise ValueError(f"Missing or unexpected {key}")
    for key in ("intro-null-call", "intro-late-call"):
        if key in markers and markers[key] != 1:
            raise ValueError(f"Rejected callback {key}")
    if "intro-late-call" in markers:
        first = markers.get("intro-late-reads", 0)
        last = markers.get("intro-late-last", 0)
        count = markers.get("intro-late-count", 0)
        if (markers.get("intro-late-offset") != 4 or markers.get("intro-alias-offset") != 4
                or markers.get("intro-null-call") != 1 or not markers.get("intro-null-obj")
                or markers.get("intro-null-obj") != markers.get("intro-late-obj")
                or not 1550 < first <= last < 1860 or not 0 < count <= last - first + 1):
            raise ValueError("Unexpected empty-callback history")
    handoff = markers.get("manual-pad-vsync", 0)
    stop = markers.get("showcase-stop-tick", 0)
    if handoff < 1800 or stop < max(1860, handoff) or "trace-time-complete" not in markers:
        raise ValueError("Incomplete handoff or early stop")
    return stop


def interval(stream):
    rows = csv.DictReader(stream, delimiter="\t")
    if tuple(rows.fieldnames or ()) != HEADER:
        raise ValueError("Expected native v2 submission log")
    points = []
    for row in rows:
        if None in row or None in row.values():
            raise ValueError("Incomplete frame record")
        us, tick, scene, queued, vcount, _ = (int(row[name]) for name in HEADER)
        if not BEGIN <= tick <= END:
            continue
        if tick != BEGIN+len(points) or scene != 7 or us <= 0 or queued <= 0 or not vcount:
            raise ValueError(f"Missing, repeated or invalid fight boundary at {tick}")
        if points and (us <= points[-1][0] or queued != points[-1][1]+1):
            raise ValueError("Discontinuous time or queue counter")
        points.append((us, queued))
    if len(points) != END-BEGIN+1:
        raise ValueError(f"Only {len(points)} of {END-BEGIN+1} fight boundaries")
    return (points[-1][0]-points[0][0])/1_000_000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("markers", type=Path, help="Run directory or list of marker names")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("frames", nargs="?", type=Path, help="frames.tsv from this profile run")
    mode.add_argument("--fast", action="store_true", help="Check fast-build markers only")
    args = parser.parse_args()
    if args.markers.is_dir():
        names = (p.name for p in args.markers.iterdir())
    else:
        names = args.markers.read_text(encoding="utf-8-sig").splitlines()
    stop = completion(names)
    if args.fast:
        print(f"PASS  stop={stop}  {END-BEGIN} fight ticks (markers only, no timing)")
        return
    with args.frames.open(encoding="ascii", newline="") as stream:
        seconds = interval(stream)
    print(f"PASS  stop={stop}  {END-BEGIN} steps in {seconds:.6f} s  "
          f"{(END-BEGIN)/seconds:.3f} steps/s  (submissions only)")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, csv.Error) as exc:
        sys.exit(f"check_fight: {exc}")