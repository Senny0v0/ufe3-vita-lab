"""Private Linux VU1 capture from an existing local runner and extracted disc.

Default: scripted, bounded capture using tools/clean_guest_host.py. --interactive
allows a stock graphical Linux runner and checks the resulting inputs only.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

from clean_guest import check_disc, check_elf, check_prelink, check_vu, require

TICKS = 1880
KEYS = ("start@260-279,start@360-379,start@440-459,start@615-626,down@760-768,"
        "circle@820-829,circle@934-942,circle@1038-1046,start@1484-1492,"
        "start@1560-1568,right@1652-1690,square@1692-1698,square@1704-1712,"
        "triangle@1730-1738,circle@1770-1778")


def check_log(lines):
    modules = set()
    ticks = []
    pad_loaded = False
    for line in lines:
        if f"[pad-script] {len(KEYS.split(','))} entries" in line:
            pad_loaded = True
        match = re.search(r"\[erx\] start ([A-Za-z0-9_]+) base=[0-9a-fA-F]{8}\b", line)
        if match:
            modules.add(match[1])
        if line.startswith("@tick "):
            m = re.match(r"@tick (\d+) .*?\bscene=([0-9a-fA-F]+)\b", line)
            require(m, "Invalid tick marker")
            tick = int(m[1])
            ticks.append(tick)
            if 1668 <= tick < 1796:
                require(int(m[2], 16) == 7, f"Battle not reached at tick {tick}")
    require(ticks == list(range(1, TICKS + 1)), "Missing ticks or incorrect headless runner")
    require(pad_loaded, "The scripted pad inputs were not loaded")
    require({"PL_00", "PL_24"} <= modules, "Both player modules must have started")
    print(f"Scripted run OK ({TICKS} ticks, two player modules, 128 battle ticks).")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True, help="Local ufe3-recomp checkout")
    p.add_argument("--runner", type=Path, required=True, help="Local Linux executable")
    p.add_argument("--output", type=Path, required=True, help="New private output directory")
    p.add_argument("--interactive", action="store_true", help="Manually play then close a stock runner")
    p.add_argument("--timeout", type=int, default=900, help="Wall-clock limit in seconds")
    args = p.parse_args()
    require(sys.platform.startswith("linux"), "Run on Linux or in WSL")
    root, exe, out = (v.resolve() for v in (args.root, args.runner, args.output))
    require(args.timeout > 0, "Timeout must be positive")
    require(not out.is_relative_to(root), "Keep captured programs outside the source checkout")
    require(not out.exists(), "Use a new output directory to exclude old captures")
    capture = out / "vu1_capture"
    require(len(os.fsencode(capture)) + 26 < 512, "Output path exceeds the upstream path buffer")
    check_elf(exe, machine=62, elf_class=2, kinds=(2, 3))
    require(os.access(exe, os.X_OK), "Runner must be executable")
    files = check_disc(root)
    check_prelink(root)
    out.mkdir(mode=0o700, parents=True)
    capture.mkdir(mode=0o700)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PS2X_")
           and k not in ("STOP_TICK", "RAMPAGES")}
    env.update(PS2X_VU1_DUMP_DIR=str(capture), PS2X_ERX_DIR=str(root / "erx/out"),
               PS2X_TRACE_ERX="1", PS2X_HIDE_DEBUG_UI="1", TZ="UTC")
    if not args.interactive:
        env.update(PS2X_PAD_SCRIPT=KEYS, STOP_TICK=str(TICKS))
    log = out / "private-run.log"
    # Keep new memory cards and other scratch writes separate from the user's
    # saves. Files are symlinked, never copied. Use a trusted local executable.
    with tempfile.TemporaryDirectory(dir=out, prefix="session-") as temp:
        cwd = Path(temp)
        for item in files:
            link = cwd / item
            link.parent.mkdir(exist_ok=True, parents=True)
            link.symlink_to(root / "disc" / item)
        for name in ("mc0", "mc1"):
            (cwd / name).mkdir()
        with log.open("xb") as stream:
            sp.run([exe, "./SLPS_254.41"], cwd=cwd, env=env, check=True, timeout=args.timeout,
                   stdout=stream, stderr=sp.STDOUT)
    if not args.interactive:
        with log.open(encoding="utf8", errors="replace") as f:
            check_log(f)
    else:
        print("Interactive run. No scripted-route claim.")
    check_vu(capture)
    print("Private capture verified at", capture)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, sp.SubprocessError) as exc:
        sys.exit(f"clean_guest_capture: {exc}")
