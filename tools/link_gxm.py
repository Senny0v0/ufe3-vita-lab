"""Compile the on-device runtime overlay and link the private ARM executable."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import struct
import subprocess as sp

from clean_guest import BOOT, check_elf, digest, nonempty, require
from native_gxm import fingerprint
from repo_paths import NATIVE_MANIFEST, SRC

GXX = "arm-vita-eabi-g++"
ARCH = ("-mtune=cortex-a9", "-march=armv7-a", "-mfpu=neon", "-mfloat-abi=hard")
STUBS = ["-lSceCtrl_stub", "-lSceDisplay_stub", "-lSceKernelThreadMgr_stub",
         "-lSceSysmem_stub", "-lSceIofilemgr_stub", "-lSceLibKernel_stub"]


def database(build: Path):
    return json.loads(nonempty(build / "compile_commands.json").read_text(encoding="utf8"))


def compile_args(entry, source, obj):
    args = shlex.split(entry["command"])
    require(Path(args[0]).name == GXX and all(f in args for f in ARCH) and
            not any(s.startswith("@") for s in args), "Unexpected ARM compile flags")
    for opt, dest in (("-c", source), ("-o", obj), ("-MF", obj.with_suffix(".d")), ("-MT", obj)):
        if opt in ("-c", "-o") or opt in args:
            require(args.count(opt) == 1, f"Expected one {opt} in the compile database")
            args[args.index(opt) + 1] = str(dest)
    return args


def guard_definitions(boot: Path):
    """Derive the ten comparison constants locally from the verified boot file."""
    data = boot.read_bytes()
    require(len(data) == 2979640 and hashlib.sha256(data).hexdigest() == BOOT,
            "Expected the original SLPS_254.41 boot file")
    # The pinned ELF has a single PT_LOAD at file offset 0x1000, VA 0x200000.
    start = 0x1000 + (0x20EECC - 8 - 0x200000)
    reference = data[start:start + 28]
    require(hashlib.sha256(reference).hexdigest() ==
            "4314276dd49fa4ed1d24e6e9a3fe996e1550432558f4c5343dfa7bf56df632ca",
            "Unexpected local entrance reference")
    # The parent check uses three more words from the same verified input.
    parent = 0x1000 + (0x20EFD0 - 0x200000)
    reference += data[parent:parent+12]
    return [f"-DUFE_GUARD_WORD_{i}=0x{value:08x}u"
            for i, value in enumerate(struct.unpack("<10I", reference))]


def compile_profile(build: Path, baseline: Path, overlay: Path, output: Path, boot: Path, flags=()):
    manifest = json.loads(NATIVE_MANIFEST.read_text(encoding="utf8"))
    require(fingerprint(overlay) == (22, manifest["v2"]), "Unverified overlay")
    guards = guard_definitions(boot)
    sources = {Path(p) for p in manifest["battle-710.patch"]["files"] if p.endswith(".cpp")}
    heap = Path("ps2xRuntime/src/lib/ps2_vita_runtime.cpp")
    sources.add(heap)
    entries = [item for item in database(build) if Path(item["file"]).is_relative_to(baseline)
               and Path(item["file"]).relative_to(baseline) in sources]
    require(len(entries) == len(sources) == len({Path(e["output"]).name for e in entries}) == 13,
            "Expected exactly 13 native translation units")
    output.mkdir(exist_ok=True, parents=True)
    for entry in entries:
        original = Path(entry["file"])
        src = overlay / original.relative_to(baseline)
        obj = output / Path(entry["output"]).name
        args = compile_args(entry, src, obj)
        if original.name == "ps2_runtime.cpp":
            args.extend(guards)
        args[1:1] = ["-I" + str(overlay / name) for name in
                     ("ps2xRuntime/src", "ps2xRuntime/include", "ps2xIOP/include", "ps2xIOP/src")]
        args += ["-iquote", str(original.parent), "-I" + str(SRC), *flags]
        print("Compile native", src.name, flush=True)
        sp.run(args, cwd=build, check=True)
        check_elf(obj, machine=40, elf_class=1, kinds=(1,))
    # The heap symbol belongs to the directly linked runner, not either archive.
    heap_entry, = [e for e in entries if Path(e["file"]) == baseline / heap]
    entries.remove(heap_entry)
    replacements = {heap_entry["output"]: str(output / Path(heap_entry["output"]).name)}
    for name, lib in (("ps2xRuntime", "libps2_runtime.a"), ("ps2xIOP", "libps2_iop.a")):
        rel = name + "/" + lib
        archive = output / lib
        shutil.copyfile(nonempty(build / rel), archive)
        inputs = [output / Path(e["output"]).name for e in entries if e["output"].startswith(name + "/")]
        members = sp.check_output(["arm-vita-eabi-ar", "t", archive], text=True).splitlines()
        require(len(inputs) == (11 if name == "ps2xRuntime" else 1) and
                all(members.count(o.name) == 1 for o in inputs), f"Wrong archive members in {lib}")
        sp.run(["arm-vita-eabi-ar", "r", archive, *inputs], check=True)
        sp.run(["arm-vita-eabi-ranlib", archive], check=True)
        replacements[rel] = str(archive)
    return replacements


def link_command(build: Path):
    data = json.loads(sp.check_output(
        ["ninja", "-t", "compdb", "-x", "CXX_EXECUTABLE_LINKER__ps2EntryRunner_Release"],
        cwd=build, text=True))
    commands = [shlex.split(part) for row in data for part in row["command"].split(" && ")
                if " -o " in part and "ps2EntryRunner" in part]
    require(len(commands) == 1 and Path(commands[0][0]).name == GXX, "Unexpected Ninja link rule")
    cmd = commands[0]
    require(Path(cmd[cmd.index("-o") + 1]).name == "ps2EntryRunner" and
            "-Wl,-z,nocopyreloc,--whole-archive,-lpthread,--no-whole-archive" in cmd,
            "Expected the whole pthread archive and the Vita runner")
    first = next(i for i, arg in enumerate(cmd) if arg.endswith(".obj"))
    return cmd[1:first], cmd[first:cmd.index("-o")]


def gap(elf: Path):
    headers = sp.check_output(["arm-vita-eabi-readelf", "-lW", elf], text=True)
    loads = [line.split() for line in headers.splitlines() if line.lstrip().startswith("LOAD ")]
    require(len(loads) >= 2, "ELF is missing a load segment")
    return int(loads[1][2], 16) - int(loads[0][2], 16) - int(loads[0][5], 16)


def make_room(dest: Path):
    # vita-elf-create places import metadata after the first load segment.
    text = sp.check_output(["arm-vita-eabi-ld", "--verbose"], text=True)
    blocks = re.split(r"(?m)^={16,} *$", text)
    marker = ". = DATA_SEGMENT_ALIGN (0x10000, 0x10000);"
    require(len(blocks) >= 3 and blocks[1].count(marker) == 1, "Unknown VitaSDK linker script")
    path = dest / "module-metadata.ld"
    path.write_text(blocks[1].replace(marker, ". = . + 0x2000;\n  " + marker), encoding="utf8")
    return "-Wl,-T," + str(path)


def verify_symbols(elf: Path, reference=False):
    names = {"ufe_gpu_draw","ufe_gpu_probe" if reference else "ufe_gpu_present","ufeSceneTick","sceGxmDraw","__wrap_InitWindow", "__wrap_EndDrawing", "pthread_attr_setstacksize",
             "pthread_create", "pthread_join", "readManualKeys", "sampleManualKeys",
             "savedManualKeys", "ps2FindVu1AotProgram(unsigned long long)"}
    names.update(f"scePower{op}{domain}ClockFrequency"
                 for op in ("Set", "Get") for domain in ("Arm", "Bus", "Gpu", "GpuXbar"))
    if not reference:
        names.update(("sceGxmDisplayQueueAddEntry", "sceGxmNotificationWait", "ufeSceneShow"))
    forbidden = ("__wrap_time", "__wrap__ZN11EeScheduler13checkpointDueEj", "initBudget()",
                 "ps2_log::log_entry(", "ps2_log::log_exit(")
    with sp.Popen(["arm-vita-eabi-nm", "-C", "--defined-only", elf], text=True, stdout=sp.PIPE) as proc:
        for line in proc.stdout:
            require(not any(key in line for key in forbidden), "Benchmark timer, limiter or guest tracing found")
            parts = line.rstrip().split(maxsplit=2)
            if len(parts) == 3:
                names.discard(parts[2])
        require(proc.wait() == 0, "Symbol inspection failed")
    require(not names, f"Missing target symbols: {sorted(names)}")


def link(build: Path, replacements: dict, vu_obj: Path, dest: Path, defines=()):
    dest.mkdir(parents=True, exist_ok=True)
    check_elf(vu_obj, machine=40, elf_class=1, kinds=(1,))
    src = SRC / "display.cpp"
    display = dest / "display.o"
    sp.run([GXX, *defines, "-std=gnu++20", "-O3", *ARCH, "-DPLATFORM_VITA", "-Wno-attributes",
            "-DPS2_DIRECT_PROFILE", "-DPS2_MANUAL_KEYS", "-DPS2_PAD_PACKET", "-c", src, "-o", display],
           cwd=dest, check=True)
    names = re.findall(r"\b__wrap_([A-Za-z0-9_]+)\(", src.read_text(encoding="utf8"))
    require(len(set(names)) == len(names) and "InitWindow" in names and "EndDrawing" in names,
            "Unexpected presenter wrappers")
    flags, args = link_command(build)
    require(len(replacements) == 3 and all(args.count(old) == 1 for old in replacements),
            "The heap object and two replacement libraries must each be linked once")
    args = [replacements.get(arg, arg) for arg in args]
    import build_gpu
    gpu=dest/"libufe_gpu.a"
    reference = "-DUFE_REFERENCE" in defines
    build_gpu.build(gpu, False, reference=reference)
    rsp = dest / "direct.rsp"
    rsp.write_text(shlex.join([str(display), str(vu_obj), *args, str(gpu), "-lSceGxm_stub", "-lSceSysmem_stub", "-lSceIofilemgr_stub", *STUBS]), encoding="utf8")
    elf = dest / "runner.elf"
    wraps = ["-Wl,--wrap=" + name for name in names]
    for attempt in range(2):
        extra = [make_room(dest)] if attempt else []
        sp.run([GXX, *flags, *wraps, *extra, "@" + str(rsp), "-o", elf], cwd=build, check=True)
        if gap(elf) >= 0x1200:
            break
    else:
        raise ValueError("Insufficient load segment space for VitaSDK import metadata")
    verify_symbols(elf, reference)
    print("Linked private ARM ELF", digest(elf), flush=True)
    return elf
