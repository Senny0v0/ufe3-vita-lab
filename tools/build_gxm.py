"""Build a private native GXM v2 device test from two pinned checkouts and local inputs.

Run tools/native_gxm.py alone to audit the source patches without a disc or SDK.
This entry point never installs, deploys, contacts a device or runs the game.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile
import zipfile

from clean_guest import (VU, check_disc, check_elf, check_runner, check_vu, digest,
                         erx_sources, nonempty, require)
from link_gxm import ARCH, GXX, compile_args, compile_profile, database, link, link_command
from native_gxm import HEADERS, prepare
from repo_paths import NATIVE_MANIFEST, SRC, TOOLS_DIR, VITA2D_LICENSE
from vu_flag_fifo import fifo
from vu_events import specialize
from vu_fold import fold
from vu_scalar_fast import optimize


# Keep the cache keys portable when the checkout moves.
VU_RULE_INPUTS = (
    TOOLS_DIR / "vu_flag_fifo.py", TOOLS_DIR / "vu_events.py", TOOLS_DIR / "vu_fold.py",
    TOOLS_DIR / "vu_scalar_fast.py", TOOLS_DIR / "link_gxm.py", TOOLS_DIR / "build_gpu.py",
    TOOLS_DIR / "repo_paths.py", NATIVE_MANIFEST, SRC / "ufe_gpu.c", SRC / "ufe_gpu.h",
    SRC / "ufe_bands.h", SRC / "ufe_stages.h", SRC / "ufe_stream.h", VITA2D_LICENSE,
)

MODULES = ("libGL.suprx", "libGLESv2.suprx", "libIMGEGL.suprx", "libgpu_es4_ext.suprx",
           "libpvrPSP2_WSEGL.suprx")
SSE_HEADER = "78632498a57bf7e080e84cb8d74c47ce93b204cece77eab79de2908eb8bc92ed"
TITLE = "UFE3 GXM v2"
TITLE_ID = "UFDR00001"
VERSION = "02.25"
PACKAGE = "ufe3-gxm-v2.vpk"


def variant(profile=False, reference=False):
    if reference:
        return "reference", ("-DUFE_PROFILE_STAGES", "-DUFE_REFERENCE")
    if profile:
        return "profile", ("-DUFE_PROFILE_STAGES",)
    return "fast", ()


def environment(sdk: Path, sse: Path):
    os.environ.update(VITASDK=str(sdk), PATH=str(sdk / "bin") + os.pathsep + os.environ["PATH"])
    for name in (GXX, "arm-vita-eabi-ar", "arm-vita-eabi-ranlib", "arm-vita-eabi-nm",
                 "arm-vita-eabi-readelf", "arm-vita-eabi-ld", "vita-elf-create", "vita-make-fself",
                 "vita-mksfoex", "vita-pack-vpk"):
        require(os.access(sdk / "bin" / name, os.X_OK), f"Missing executable in VitaSDK: {name}")
    for name in ("share/vita.toolchain.cmake", "share/vita.cmake", "arm-vita-eabi/lib/libraylib.a",
                 "arm-vita-eabi/lib/libSDL2.a"):
        nonempty(sdk / name)
    text = nonempty(sse / "sse2neon.h").read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(text).hexdigest() == SSE_HEADER, "Unexpected sse2neon.h")
    print(sp.check_output([GXX, "--version"], text=True).splitlines()[0], flush=True)


def attach_guest(tools: Path, native: Path):
    # These are private links to the user's *own* freshly generated files.
    for rel in ("src/runner", *["include/" + n for n in HEADERS]):
        source = tools / "ps2xRuntime" / rel
        target = native / "ps2xRuntime" / rel
        require(source.exists(), f"Missing local runner input {rel}")
        if not target.exists() and not target.is_symlink():
            target.symlink_to(source, target_is_directory=source.is_dir())
        require(target.is_symlink() and target.resolve() == source.resolve(), f"Stale runner input {rel}")


def configure(native: Path, build: Path, sdk: Path, sse: Path):
    flags = [
        "-DCMAKE_TOOLCHAIN_FILE=" + str(sdk / "share/vita.toolchain.cmake"),
        "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
        "-DCMAKE_NINJA_FORCE_RESPONSE_FILE=ON", "-DCMAKE_CXX_FLAGS=-mtune=cortex-a9",
        "-DCMAKE_EXE_LINKER_FLAGS=-Wl,-z,nocopyreloc,--whole-archive,-lpthread,--no-whole-archive",
        "-DFETCHCONTENT_SOURCE_DIR_SSE2NEON=" + str(sse), "-DFETCHCONTENT_FULLY_DISCONNECTED=ON",
        "-DPS2X_BUILD_RUNTIME=ON", "-DPS2X_BUILD_RECOMP=OFF", "-DPS2X_BUILD_ANALYZER=OFF",
        "-DPS2X_BUILD_TEST=OFF", "-DPS2X_BUILD_STUDIO=OFF", "-DPS2X_IOP_BUILD_TESTS=OFF",
        "-DPS2X_ENABLE_DEBUG_UI=OFF", "-DPS2X_ENABLE_FFMPEG=OFF", "-DPS2X_ENABLE_SCCACHE=OFF",
        "-DPS2X_ENABLE_RUNTIME_LOGS=OFF", "-DPS2X_ENABLE_AGRESSIVE_LOGS=OFF",
        "-DPS2X_FUNC_HISTOGRAM=OFF", "-DPS2X_ENABLE_IOP_RPC_TRACE=OFF",
        "-DPS2X_ENABLE_RUNNER_PCH=ON", "-DPS2X_ENABLE_RUNNER_UNITY_BUILD=ON",
        "-DPS2X_RUNNER_UNITY_BUILD_BATCH_SIZE=4", "-DPS2X_VITA_CREATE_PACKAGE=OFF",
        "-DPS2X_VITA_TITLEID=" + TITLE_ID, "-DPS2X_VITA_VERSION=01.18",
        "-DPS2X_DEFAULT_BOOT_ELF=ux0:data/UFEV00001/game/SLPS_254.41",
    ]
    sp.run(["cmake", "-S", native, "-B", build, "-G", "Ninja", *flags], check=True)
    entries = database(build)
    banned = ("-DPS2_RUNTIME_LOGS=1", "-DAGRESSIVE_LOGS=1", "-DPS2_FUNCTION_LOG_TRACKER",
              "-DPS2X_ENABLE_IOP_RPC_TRACE=1", "-flto")
    require(not any(arg in e["command"] for e in entries for arg in banned), "Unexpected ARM tracing or LTO")
    special = [e for e in entries if "-marm " in e["command"]]
    require(len(special) == 2 and {Path(e["file"]).name for e in special} ==
            {"sub_0033ADF8_0x33adf8.cpp", "sub_00343990_0x343990.cpp"}, "Expected two large ARM units")
    require(all("-O1" in e["command"] and "cmake_pch" not in e["command"] for e in special),
            "Wrong ARM exception flags")
    link_command(build)
    print("ARM compile and linker settings checked", flush=True)
    return [e["output"] for e in special]


def generate_unit(generator: Path, image: Path, source: Path):
    require(image.name in VU and digest(image) == VU[image.name], "Unverified VU1 input")
    gen = sp.run([sys.executable, "-I", "-B", generator, source, image],
                 check=True, text=True, capture_output=True)
    require(re.findall(r"unsupported pairs (\d+)", gen.stderr) == ["0"], "Unsupported VU1 instructions")
    text, count = re.subn(
        r"^    if \(g_vu1AotTraceHook\) \{ s\.cycles = t\.cyc; g_vu1AotTraceHook\(1, 0x[a-f0-9]+, s\); \}\n",
        "", source.read_text(encoding="utf8"), flags=re.M)
    require(count == 2048, "Unexpected VU1 hook count")
    source.write_text(optimize(fold(specialize(fifo(text)))), encoding="utf8")


def vu1(game: Path, capture: Path, build: Path, out: Path):
    check_vu(capture)
    generator = nonempty(game / "vu1aot/vu1aot.py")
    entries = [e for e in database(build) if Path(e["file"]).name == "ps2_vu1_core.cpp"]
    require(len(entries) == 1, "Expected one VU1 core translation unit")
    entry = entries[0]
    out.mkdir(exist_ok=True)
    obj = out / "compiled.o"
    stamp = out / "manifest.json"
    rules = {"sources": VU, "generator": digest(generator), "rule": digest(Path(__file__)),
             "compile": entry["command"], "compiler": sp.check_output([GXX, "--version"], text=True),
             **{path.name: digest(path) for path in VU_RULE_INPUTS}}
    if stamp.is_file() and obj.is_file() and json.loads(stamp.read_text())["rules"] == rules:
        check_vu(capture, out)
        return obj
    parts = []
    for i, name in enumerate(sorted(VU)):
        print("Build private VU1 unit", i + 1, flush=True)
        source, part = out / f"unit{i}.cpp", out / f"unit{i}.o"
        generate_unit(generator, capture / name, source)
        args = [v for v in compile_args(entry, source, part) if v not in ("-O3", "-ffast-math")]
        args += ["-O1", "-fno-tree-tail-merge", "-fno-schedule-insns", "-fno-schedule-insns2",
                 "-ffp-contract=off", "-fno-strict-aliasing", "-fno-math-errno", "-Wno-attributes"]
        sp.run(args, cwd=build, check=True)
        parts.append(part)
    sp.run([GXX, "-r", *ARCH[1:], *parts, "-o", obj], check=True)
    check_elf(obj, machine=40, elf_class=1, kinds=(1,))
    stamp.write_text(json.dumps({"rules": rules, "object": digest(obj)}, indent=2) + "\n", encoding="utf8")
    check_vu(capture, out)
    return obj


def verify_erx(game: Path, work: Path):
    with tempfile.TemporaryDirectory(dir=work, prefix="erx-check-") as tmp:
        sp.run([sys.executable, "-I", "-B", game / "erx/erx_prelink.py", "--root", game, "--out", tmp],
               cwd=game, check=True, stdout=sp.DEVNULL)
        sources = erx_sources(game)
        require({f.stem for f in Path(tmp).glob("*.bin")} == sources.keys(), "ERX list mismatch")
        for name in sources:
            file = name + ".bin"
            require(digest(Path(tmp) / file) == digest(game / "erx/out" / file), f"Stale ERX image {file}")


def verify_package(path: Path, files: dict[str, Path]):
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist()) == len(set(z.namelist())) == 66 and set(z.namelist()) == files.keys(),
                "Unexpected VPK contents")
        for name, source in files.items():
            with z.open(name) as fd:
                h = hashlib.sha256()
                for block in iter(lambda: fd.read(4 << 20), b""):
                    h.update(block)
            require(h.hexdigest() == digest(source), f"VPK mismatch for {name}")
        with z.open("eboot.bin") as fd:
            require(fd.read(4) == b"SCE\0", "Invalid Vita executable")
        sfo = z.read("sce_sys/param.sfo")
        magic, _, keys, data, count = struct.unpack_from("<4sIIII", sfo)
        require(magic == b"\0PSF", "Invalid SFO")
        metadata = {}
        for i in range(count):
            key, kind, length, _, value = struct.unpack_from("<HHIII", sfo, 20 + 16 * i)
            if kind == 0x0204:
                field = sfo[keys + key:].split(b"\0", 1)[0].decode("ascii")
                metadata[field] = sfo[data + value:data + value + length].rstrip(b"\0").decode("utf8")
        require((metadata.get("TITLE_ID"), metadata.get("APP_VER"), metadata.get("TITLE")) ==
                (TITLE_ID, VERSION, TITLE), "Wrong package title or version")


def package(dest: Path, modules: Path, erx: Path):
    libs = {f"module/{name}": nonempty(modules / name) for name in MODULES}
    images = {f"erx/out/{p.name}": nonempty(p) for p in sorted(erx.glob("*.bin"))}
    require(len(images) == 59, "Expected 59 prelinked images")
    nonempty(dest / "runner.elf")
    with tempfile.TemporaryDirectory(dir=dest, prefix="pack-") as temp:
        cwd = Path(temp)
        sp.run(["vita-elf-create", dest / "runner.elf", "runner.velf"], cwd=cwd, check=True)
        sp.run(["vita-make-fself", "-c", "runner.velf", "eboot.bin"], cwd=cwd, check=True)
        sp.run(["vita-mksfoex", "-d", "PARENTAL_LEVEL=1", "-d", "ATTRIBUTE2=12",
                "-s", "APP_VER=" + VERSION, "-s", "TITLE_ID=" + TITLE_ID, TITLE, "param.sfo"],
               cwd=cwd, check=True)
        extras = [s for target, path in libs.items() for s in ("-a", f"{path}={target}")]
        sp.run(["vita-pack-vpk", *extras, "-s", "param.sfo", "-b", "eboot.bin", PACKAGE],
               cwd=cwd, check=True)
        with zipfile.ZipFile(cwd / PACKAGE, "a", compression=zipfile.ZIP_DEFLATED) as z:
            for target, src in images.items():
                z.write(src, target)
        verify_package(cwd / PACKAGE, {"eboot.bin": cwd / "eboot.bin", "sce_sys/param.sfo": cwd / "param.sfo",
                                       **libs, **images})
        print("Checked 66 package entries. SELF SHA256", digest(cwd / "eboot.bin"), flush=True)
        os.replace(cwd / PACKAGE, dest / PACKAGE)
    print("Private package", dest / PACKAGE)
    return dest / PACKAGE


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "work", "sse2neon"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--sdk", type=Path, default=os.environ.get("VITASDK"))
    p.add_argument("--capture", type=Path, help="Verified vu1_capture directory")
    p.add_argument("--modules", type=Path, help="Directory with the five local runtime modules")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--configure-only", action="store_true")
    p.add_argument("--profile-stages", action="store_true", help="Log stage median/P95 on device")
    p.add_argument("--reference", action="store_true", help="Profile the synchronous 02.20 renderer")
    options = p.parse_args()
    require(sys.platform.startswith("linux") and __debug__, "Use Linux Python without optimization flags")
    require(options.sdk is not None and options.jobs >= 1, "Set VITASDK or --sdk and use positive --jobs")
    if not options.configure_only:
        require(options.capture and options.modules, "--capture and --modules are required")
        for name in MODULES:
            nonempty(options.modules / name)
        check_vu(options.capture)
    os.umask(0o077)
    game, work, sdk, sse = (path.resolve() for path in (options.root, options.work, options.sdk, options.sse2neon))
    for path in (game, work, sdk, sse):
        require(not any(c in str(path) for c in "\n\r,;"), "Avoid commas or semicolons in Linux build paths")
    os.environ["VITASDK"]=str(sdk)
    environment(sdk, sse)
    native, profile = prepare(game, work)
    tools = game / "tools/PS2Recomp"
    check_disc(game)
    check_runner(game, tools)
    verify_erx(game, work)
    attach_guest(tools, native)
    build = work / "arm"
    special = configure(native, build, sdk, sse)
    if options.configure_only:
        return
    sp.run(["ninja", "-C", build, "-j1", *special], check=True)
    sp.run(["ninja", "-C", build, "-j", str(options.jobs), "ps2EntryRunner"], check=True)
    mode, flags = variant(options.profile_stages, options.reference)
    libs = compile_profile(build, native, profile, work / "replacement" / mode,
                           game / "disc/SLPS_254.41", flags)
    vu = vu1(game, options.capture.resolve(), build, work / "vu1-arm-scalar")
    dest = work / "device" / mode
    link(build, libs, vu, dest, flags)
    package(dest, options.modules.resolve(), game / "erx/out")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, IndexError, struct.error, zipfile.BadZipFile,
            sp.SubprocessError) as exc:
        sys.exit(f"build_gxm: {exc}")
