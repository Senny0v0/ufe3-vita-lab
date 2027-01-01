"""Local preparation checks for the original disc -> host runner -> VU1 build.

Python 3.10+ and the standard library. No downloader, image extractor or
packager. Only 'prelink' writes anything, via the pinned upstream generator.
All disc and compiler outputs stay in the builder's private working tree.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys


PROJECT = "88d0e29cf0272bffe5d0e849a9c6937e44d40c68"
TOOLS = "c5a9d02573410a2085a4b4b831b0b68ba3515440"
# Text fingerprints are over LF line endings. Windows exports can be CRLF.
SOURCES = {
    "patches/ps2recomp.patch": "bb6a21f33e84fd1852516f8582917f7dec7ed997c00fbe41e6a89bc4378baa14",
    "setup.sh": "7d8c14a41fd8ceede025add82c42c1f6dc15e43d397513934dd93d0ecd5e23be",
    "rebuild.sh": "a37d3c8ba3e42079d4e26559eda126a2f722e508ca57b848cda0ee567cc28264",
    "work/ufe3.toml": "d3213339746def9fab17beb361a9950231b6e1f00f69d2166192f4a4859a8eb6",
    "game/ufe3_overrides.cpp": "4381c4c5a0a0b052a879098cc0309da1caea85c6abe7a88fcbde2d4244e8a44b",
    "erx/erx_prelink.py": "4e3c99885f48a3e1972b9e1e629c53e00f314935d14e9a20a5839187282507ce",
    "erx/step2/erx_bindings.py": "6f047ac9057c1a3487ad5d652ae23be8f1c0b24a8c32909aaed4004516efe861",
    "erx/step2/erx_post.py": "6412341a5ba27d7b6e97f1993f9edf09d2d6df39d35691dd7955e013719b06a7",
    "erx/step2/erx_wrap.py": "15fc2c9dd874116a452798b36005d87d49a509aeceb6f55a4221613b00bb0163",
    "erx/step3/erx_tables.py": "b8693a458136311aaf0a12a8c8986ba630088fe6abd310059a41d725e6284feb",
    "vu1aot/vu1aot.py": "babcec2cbd879c62fef0aa81c769cb2bf92a80dc5e98a50b9a9c2110c709e2fd",
}
BOOT = "97f4994b457201bfa703b681e627956b17b6134d1f62e4cec4f39a9d6cd5cd30"
DISC = "164998c0b0f6416e8189f71b4aadf8e5feaaded2985b8050072dc34c76938d46"
ROOT_FILES = ("SYSTEM.CNF", "SLPS_254.41", "SOUNDMAN.IRX", "IOPRP300.IMG",
              "FILE1.BIN", "FILE2.BIN", "FILE3.BIN", "FILE4.BIN")
VU = {
    "vu1_e63b935fb674cad2.bin": "31b1cdbf58965b83fd00a7a24bf06859d37a5657dc06c2b72f4f7aa560c62656",
    "vu1_936c3474a1b2e98f.bin": "123cf7b6a1bfceb2a57ebea8c42f8a3350eee6e45e782b240793e68044be63af",
    "vu1_df1980cd2617d58b.bin": "54e18f07f09da235545a8ca82e32e6c47e03eeee3685d327d554cffc9c10572d",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(path: Path):
    require(path.is_file() and path.stat().st_size > 0, f"Missing or empty: {path}")
    return path


def digest(path: Path):
    h = hashlib.sha256()
    with nonempty(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def aggregate(files: dict[str, str]):
    manifest = "".join(f"{value}  {key}\n" for key, value in sorted(files.items()))
    return hashlib.sha256(manifest.encode("ascii")).hexdigest()


def verify_sources(root: Path, tools: Path | None = None):
    crlf = 0
    for name, pinned in SOURCES.items():
        raw = nonempty(root / name).read_bytes()
        crlf += int(b"\r\n" in raw)
        require(hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == pinned,
                f"{name} differs from the tested project snapshot")
    if tools is not None:
        for repo, pin in ((root, PROJECT), (tools, TOOLS)):
            require((repo / ".git").exists(), f"Expected a Git checkout: {repo}")
            actual = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--verify", "HEAD"],
                                             text=True).strip()
            require(actual == pin, f"Unexpected HEAD at {repo}, expected {pin}")
    print(f"Source fingerprints OK ({len(SOURCES)}). Git HEADs checked: {tools is not None}.")
    if crlf:
        print(f"{crlf} text inputs have CRLF. Use an LF checkout for the Linux build.")


def erx_sources(root: Path):
    found = {}
    for sub in ("PLAYER00", "PLAYER20", "MISN"):
        for p in (root / "disc/ERX" / sub).iterdir():
            if p.suffix.upper() == ".ERX":
                require(p.suffix == ".ERX" and p.stem not in found, "ERX case or name collision")
                found[p.stem] = nonempty(p)
    require(len(found) == 59 and {"PL_00", "PL_24", "MISN_7"} <= found.keys(),
            "Expected 59 distinct modules from the Japanese release")
    return found


def check_disc(root: Path):
    disc = root / "disc"
    require(disc.is_dir(), "Supply the extracted files in <project>/disc/ with their original names")
    boot = nonempty(disc / "SLPS_254.41")
    require(boot.stat().st_size == 2979640 and digest(boot) == BOOT, "Unexpected boot executable")
    files = [disc / name for name in ROOT_FILES]
    files.extend(erx_sources(root).values())
    files.extend(p for p in (disc / "IRX").iterdir() if p.suffix == ".IRX")
    require(len(files) == 74, "Expected 74 disc inputs")
    hashes = {p.relative_to(disc).as_posix(): digest(p) for p in files}
    require(aggregate(hashes) == DISC, "File names or data differ from the reference release")
    print("Local disc OK (74 required files, SLPS_254.41, 59 ERX).")
    return hashes


def check_prelink(root: Path):
    src = erx_sources(root)
    out = root / "erx/out"
    doc = json.loads(nonempty(out / "manifest.json").read_text(encoding="utf8"))
    modules = doc["modules"]
    require(len(modules) == 59 and {m["name"] for m in modules} == src.keys(), "ERX manifest mismatch")
    require({p.stem for p in out.glob("*.bin")} == src.keys(), "Missing or stale prelinked ERX files")
    end = doc["region_base"]
    for m in modules:
        name = m["name"]
        size = nonempty(out / (name + ".bin")).stat().st_size
        require(m["verified"] is True and m["size"] == size and
                m["path"] == src[name].relative_to(root).as_posix() and
                m["base"] == ((end + 255) & ~255), f"Invalid ERX entry for {name}")
        end = m["base"] + size
    require(doc["region_base"] == 0x1C00000 and end == doc["region_end"] <= 0x1F00000 and
            (out / "MISN_7.bin").stat().st_size == 0x11E0, "Unexpected ERX layout")
    print("Local ERX layout OK (59 files and 59 upstream verification flags).")


def prelink(root: Path):
    verify_sources(root)
    out = root / "erx/out"
    require(not out.is_symlink() and out.resolve().is_relative_to(root), "Unexpected ERX output location")
    if out.exists():
        require(all(p.name == "manifest.json" and p.is_file() and not p.is_symlink() for p in out.iterdir()),
                "Prelink expects a fresh erx/out containing at most the stock manifest")
    check_disc(root)
    subprocess.run([sys.executable, "-I", "-B", str(root / "erx/erx_prelink.py"), "--root", str(root)],
                   cwd=root, check=True)
    check_prelink(root)


def check_elf(path: Path, *, machine: int, elf_class: int, kinds: tuple[int, ...]):
    with nonempty(path).open("rb") as stream:
        header = stream.read(20)
    require(len(header) == 20 and header[:6] == b"\x7fELF" + bytes([elf_class, 1]),
            f"Unexpected ELF header: {path}")
    kind, code = struct.unpack_from("<HH", header, 16)
    require(kind in kinds and code == machine, f"Unexpected ELF machine or type: {path}")


def check_runner(root: Path, tools: Path, host_build: Path | None = None):
    check_prelink(root)
    out, step2, step3 = root / "work/output", root / "erx/step2/out", root / "erx/step3/out"
    runner = tools / "ps2xRuntime/src/runner"
    include = tools / "ps2xRuntime/include"
    units = {p.name for p in out.glob("*.cpp")}
    require({"register_functions.cpp", "sub_0033ADF8_0x33adf8.cpp", "sub_00343990_0x343990.cpp"} <= units,
            "Expected the split EE compiler output, including the two large ARM-mode functions")
    for name in ("ps2_recompiled_functions.h", "ps2_recompiled_stubs.h"):
        nonempty(out / name)
    for name in ("erx_register.cpp", "erx_recompiled_functions.h", "erx_recompiled_stubs.h",
                 "erx_bindings.json"):
        nonempty(step2 / name)
    expected_mods = erx_sources(root).keys()
    cfg = root / "erx/step2/cfg"
    require({p.stem for p in cfg.glob("*.toml")} == expected_mods, "Missing or stale ERX configurations")
    require(not (runner / "ufe3_vu1_aot.cpp").exists(),
            "The ARM branch links VU1 separately. Rebuild host sources without vu1aot/images/*.bin.")
    groups = [(out, "*.cpp", runner), (out, "*.h", include), (root / "game", "*.cpp", runner),
              (step2, "*.cpp", runner / "erx"), (step2, "*.h", runner / "erx"),
              (step3, "erx_tables.h", include), (step3, "erx_tables.cpp", runner)]
    mirrored = {}
    for folder, pattern, target in groups:
        inputs = list(folder.glob(pattern))
        require(inputs, f"Empty upstream generation stage: {folder}/{pattern}")
        for src in inputs:
            dst = target / src.name
            key = dst.relative_to(tools).as_posix()
            require(key not in mirrored, f"Duplicate runner input: {key}")
            value = digest(src)
            require(value == digest(dst), f"Stale runner input: {key}")
            mirrored[key] = value
    for folder in (runner, runner / "erx"):
        for p in folder.glob("*.cpp"):
            require(p.relative_to(tools).as_posix() in mirrored, f"Unexpected runner unit: {p.name}")
    if host_build is not None:
        nonempty(host_build / "compile_commands.json")
        check_elf(host_build / "ps2xRuntime/ps2EntryRunner", machine=62, elf_class=2, kinds=(2, 3))
    print(f"Runner staging OK ({len(units)} EE units, {len(mirrored)} matching files).")
    print("Local runner input-set SHA256", aggregate(mirrored))


def check_vu(capture: Path, compiled: Path | None = None):
    for name, expected in VU.items():
        path = nonempty(capture / name)
        require(path.stat().st_size == 16384 and digest(path) == expected, f"Unexpected VU1 image: {name}")
    print("Three selected VU1 images OK (16 KiB each).")
    extra = {p.name for p in capture.glob("vu1_*.bin")} - VU.keys()
    if extra:
        print(f"{len(extra)} additional VU1 images. The ARM build uses only the selected three.")
    if compiled is not None:
        doc = json.loads(nonempty(compiled / "manifest.json").read_text(encoding="utf8"))
        obj = compiled / "compiled.o"
        require(doc["rules"]["sources"] == VU and doc["object"] == digest(obj),
                "The ARM object or its recorded input set changed")
        check_elf(obj, machine=40, elf_class=1, kinds=(1,))
        print("ARM relocatable object and local build manifest agree.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    stages = p.add_subparsers(dest="step", required=True)
    for step in ("source", "check", "prelink", "erx", "runner"):
        q = stages.add_parser(step)
        q.add_argument("--root", required=True, type=Path, help="Local ufe3-recomp root")
        if step in ("source", "runner"):
            q.add_argument("--tools", type=Path, help="Default: <root>/tools/PS2Recomp")
        if step == "source":
            q.add_argument("--require-git", action="store_true", help="Also require both pinned Git HEADs")
        if step == "runner":
            q.add_argument("--host-build", type=Path, help="Also check the Linux runner and compile database")
    q = stages.add_parser("vu1")
    q.add_argument("--capture", type=Path, required=True)
    q.add_argument("--compiled", type=Path, help="Optional ARM output directory with compiled.o and manifest.json")
    args = p.parse_args()
    if args.step == "vu1":
        check_vu(args.capture, args.compiled)
        return
    root = args.root.resolve()
    require(root.is_dir(), f"Project directory unavailable: {root}")
    tools = getattr(args, "tools", None) or root / "tools/PS2Recomp"
    if args.step == "source":
        verify_sources(root, tools if args.require_git else None)
    elif args.step == "check":
        check_disc(root)
    elif args.step == "prelink":
        prelink(root)
    elif args.step == "erx":
        check_prelink(root)
    elif args.step == "runner":
        check_runner(root, tools, args.host_build)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"clean_guest: {exc}")
