"""Reconstruct just the native source layers from pinned Git objects.

Does not need a disc, compiler, binary module or previously built runtime.
Only writes in the caller's separate, private work directory.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tarfile
import tempfile

from clean_guest import TOOLS, aggregate, digest, require, verify_sources
from repo_paths import NATIVE_MANIFEST, PATCHES, ROOT

ROOTS = ("CMakeLists.txt", "ps2xRuntime/CMakeLists.txt", "ps2xRuntime/cmake",
         "ps2xRuntime/include", "ps2xRuntime/src/lib", "ps2xRuntime/src/main.cpp",
         "ps2xIOP/CMakeLists.txt", "ps2xIOP/include", "ps2xIOP/src")
TRACE = "ps2xRuntime/src/vita_startup_trace.h"
HEADERS = ("ps2_recompiled_functions.h", "ps2_recompiled_stubs.h", "erx_tables.h")


def native(path: Path):
    return (not path.is_absolute() and ".." not in path.parts and path.name not in HEADERS and
            (path.as_posix() == TRACE or any(path.is_relative_to(root) for root in ROOTS)) and
            (path.name in ("CMakeLists.txt","gxm_scene.inc") or path.suffix in (".cpp", ".c", ".h", ".hpp", ".cmake")))


def fingerprint(folder: Path):
    files = {}
    for name in (*ROOTS, TRACE):
        start = folder / name
        for file in [start] if start.is_file() else start.rglob("*"):
            rel = file.relative_to(folder)
            if native(rel) and file.is_file():
                require(not file.is_symlink(), f"Unexpected native symlink {rel}")
                files[rel.as_posix()] = digest(file)
    return len(files), aggregate(files)


def apply(folder: Path, patch: bytes, filters=()):
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(folder.parent))
    for options in (["--check"], []):
        sp.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn",
                *filters, *options], input=patch, cwd=folder, env=env, check=True)


def extract(tools: Path, stage: Path):
    # Archive the native source paths from the commit, ignoring both local
    # checkout edits and the precompiled modules tracked by the tools repo.
    archive = sp.check_output(["git", "-C", tools, "archive", "--format=tar", TOOLS, *ROOTS])
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as entries:
        for item in entries:
            rel = Path(item.name)
            if not item.isfile() or not native(rel):
                continue
            data = entries.extractfile(item).read().replace(b"\r\n", b"\n")
            require(b"\0" not in data, f"Unexpected binary entry {rel}")
            (stage / rel).parent.mkdir(parents=True, exist_ok=True)
            (stage / rel).write_bytes(data)


def overlay(folder: Path, patch: str, manifest: dict):
    data = (PATCHES / patch).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(data).hexdigest() == manifest["sha256"], f"Patch changed: {patch}")
    for name, (before, _) in manifest["files"].items():
        path = folder / name
        require(native(Path(name)), f"Unexpected patch target {name}")
        require((digest(path) if path.exists() else None) == before, f"Wrong input for {name}")
    apply(folder, data)
    for name, (_, after) in manifest["files"].items():
        require(digest(folder / name) == after, f"Wrong output for {name}")


def prepare(game: Path, work: Path):
    tools = game / "tools/PS2Recomp"
    require(not any(work.is_relative_to(p) or p.is_relative_to(work) for p in (game, ROOT)),
            "Choose a separate work directory outside the two source trees")
    verify_sources(game, tools)
    meta = json.loads(NATIVE_MANIFEST.read_text(encoding="utf8"))
    stage = work / "native"
    profile = work / "profile/source"
    for p in (work / "profile", stage, profile):
        require(not p.is_symlink(), f"Unexpected output symlink {p.name}")
    if not stage.exists() and not profile.exists():
        require(not work.exists() or not any(work.iterdir()), "Use a new or empty private work directory")
        work.mkdir(parents=True, mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work, prefix="replay-") as tmp:
            base, changed = Path(tmp) / "native", Path(tmp) / "profile"
            base.mkdir()
            changed.mkdir()
            extract(tools, base)
            upstream = (game / "patches/ps2recomp.patch").read_bytes().replace(b"\r\n", b"\n")
            filters = ["--include=" + k + ("*" if "." not in Path(k).name else "") for k in ROOTS]
            apply(base, upstream, filters)
            require(fingerprint(base) == (meta["base_count"], meta["base"]), "Changed patched upstream")
            overlay(base, "vita-runtime.patch", meta["vita-runtime.patch"])
            for name, (before, _) in meta["battle-710.patch"]["files"].items():
                require(native(Path(name)), f"Unexpected profile file {name}")
                if before:
                    (changed / name).parent.mkdir(exist_ok=True, parents=True)
                    (changed / name).write_bytes((base / name).read_bytes())
            overlay(changed, "battle-710.patch", meta["battle-710.patch"])
            profile.parent.mkdir()
            require(fingerprint(changed) == (17,meta["profile"]), "Intermediate profile mismatch")
            overlay(changed, "native-gxm.patch",meta["native-gxm.patch"])
            require(fingerprint(changed) == (19, meta["gxm"]), "02.14 renderer mismatch")
            overlay(changed, "handoff-720.patch", meta["handoff-720.patch"])
            require(fingerprint(changed) == (21, meta["device"]), "02.20 source mismatch")
            # This runner object owns newlib's heap size. Leave the 02.20 tree alone.
            heap = Path("ps2xRuntime/src/lib/ps2_vita_runtime.cpp")
            (changed / heap).write_bytes((base / heap).read_bytes())
            overlay(changed, "native-gxm-v2.patch", meta["native-gxm-v2.patch"])
            base.rename(stage)
            changed.rename(profile)
    require(fingerprint(stage) == (meta["stage_count"], meta["stage"]), "Baseline source mismatch")
    require(fingerprint(profile) == (22, meta["v2"]),
            "Expected the v2 source profile. Use a fresh directory for each version.")
    for name in ("vita-runtime.patch", "battle-710.patch", "native-gxm.patch", "handoff-720.patch", "native-gxm-v2.patch"):
        raw = (PATCHES / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == meta[name]["sha256"], f"Changed patch {name}")
    print("Verified native GXM v2 on 02.20 (13 C++ files and 9 headers/includes).", flush=True)
    return stage, profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Pinned ufe3-recomp checkout")
    parser.add_argument("--work", required=True, type=Path, help="Private Linux build directory")
    args = parser.parse_args()
    prepare(args.root.resolve(), args.work.resolve())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, sp.SubprocessError, tarfile.TarError) as exc:
        sys.exit(f"native_gxm: {exc}")
