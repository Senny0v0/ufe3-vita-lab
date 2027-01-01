"""Build a private, windowless Linux runner from an existing Ninja host build.

Only two host runtime units need rewriting. The linker reuses the local
builder's existing objects. This never generates or stages guest source files.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shlex
import subprocess as sp
import sys

from clean_guest import check_elf, nonempty, require


LIB = Path("ps2xRuntime/src/lib")
IOP = Path("ps2xIOP/src")
RUNTIME = LIB / "ps2_runtime.cpp"
SCHEDULER = LIB / "Kernel/EeScheduler.cpp"
# Restrict overrides to native TUs already compared in the Linux benchmark.
BASE = {
    "ps2_runtime.cpp", "EeScheduler.cpp", "gs_cpu_backend.cpp", "ps2_memory.cpp",
    "iop_emulator.cpp", "iop_kernel.cpp", "iop_memory.cpp", "Pad.cpp", "ps2_pad.cpp",
    "ps2_iop_host.cpp", "ps2_vfs.cpp", "MemoryCard.cpp", "gs_frontend.cpp", "iop_subsystem.cpp",
}
EXTRA = {"ps2_ipu.cpp", "ps2_vif1_interpreter.cpp", "IPU_MultiISA.cpp", "yuv2rgb.cpp",
         "ps2_vu1_core.cpp"}


def replace_once(text: str, old: str, new: str) -> str:
    require(text.count(old) == 1, f"Unexpected runtime anchor: {old!r}")
    return text.replace(old, new)


def transform_runtime(text: str) -> str:
    include = '#include "ps2_runtime.h"'
    text = replace_once(text, include, include + '\n#include "Kernel/Stubs/Pad.h"')
    window = "        SetConfigFlags(FLAG_WINDOW_RESIZABLE);"
    text = replace_once(text, window, "        return true;\n" + window)
    marker = "    // A blank image to use as a framebuffer"
    require(text.count(marker) == 1, "Expected the pinned Linux framebuffer loop")
    prefix, tail = text.split(marker)
    require("void PS2Runtime::run()" in prefix and "m_eeScheduler->run();" in tail and
            "\nvoid PS2Runtime::" not in tail, "Unexpected PS2Runtime::run layout")
    body = """
    ps2_stubs::setPadOverrideState(0xffffu, 0x80u, 0x80u, 0x80u, 0x80u);
    ThreadNaming::SetCurrentThreadName("GameThread");
    m_eeScheduler->reset(m_memory.getRDRAM(), m_cpuContext);
"""
    if '#include "runtime/gs/gs_path1_queue.h"' in prefix:
        mode = ", gs_stream::Delivery::GeometryPage" if "gs_stream::Delivery::GeometryPage" in tail else ""
        body += ("    gs_stream::Session rasterSession(&m_gifArbiter, &m_gs,\n"
                 "        [](void *p, const uint8_t *v, uint32_t n) {\n"
                 "            static_cast<GS*>(p)->processGIFPacket(v, n);\n"
                 "        }" + mode + ");\n")
    if '#include "runtime/vu_replay.h"' in prefix:
        body += "    vu_replay::Session vuCache;\n"
    return prefix + body + """    m_eeScheduler->run();
    ps2_stubs::clearPadOverrideState();
}
"""


def transform_scheduler(text: str) -> str:
    include = '#include "runtime/ee_scheduler.h"'
    text = replace_once(text, include, include + r'''
#include "runtime/gs/gs_frontend.h"
#include "ps2_runtime.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
extern "C" std::time_t __wrap_time(std::time_t *p) noexcept
{
    constexpr std::time_t fixed = 1767225600;
    if (p) *p = fixed;
    return fixed;
}''')
    tick = "        ++m_vsyncTick;"
    return replace_once(text, tick, tick + r'''
        {
            static const char *limit = std::getenv("STOP_TICK");
            static const unsigned long last = limit ? std::strtoul(limit, nullptr, 10) : 1880u;
            m_runtime.gs().latchHostPresentationFrame();
            unsigned scene = 0;
            std::memcpy(&scene, m_rdram + 0x42ab5cu, 4);
            std::fprintf(stderr, "\n@tick %llu scene=%x\n",
                         static_cast<unsigned long long>(m_vsyncTick), scene);
            if (m_vsyncTick >= last) requestStop();
        }''')


def selected(roots: list[Path], rel: Path) -> Path:
    for root in roots:
        if (root / rel).is_file():
            return root / rel
    raise ValueError(f"Missing runtime source {rel}")


def prepare(roots: list[Path]) -> dict[Path, str]:
    for rel, token in ((LIB / "Kernel/Stubs/Pad.cpp", "PS2X_PAD_SCRIPT"),
                       (LIB / "vu/ps2_vu1_core.cpp", "PS2X_VU1_DUMP_DIR")):
        require(token in selected(roots, rel).read_text(encoding="utf8"),
                f"Missing {token}. Apply the pinned project patch before building.")
    return {rel: transform(selected(roots, rel).read_text(encoding="utf8"))
            for rel, transform in ((RUNTIME, transform_runtime), (SCHEDULER, transform_scheduler))}


def jobs(build: Path, tools: Path, roots: list[Path]):
    records = json.loads(nonempty(build / "compile_commands.json").read_text(encoding="utf8"))
    names = {RUNTIME.name, SCHEDULER.name}
    if len(roots) > 1:
        names |= BASE
    found = {}
    for entry in records:
        source = Path(entry["file"])
        if source.name not in names | EXTRA:
            continue
        cwd = Path(entry["directory"])
        source = (cwd / source).resolve()
        if not any(source.is_relative_to(tools / d) for d in (LIB, IOP)):
            continue
        args = entry.get("arguments") or shlex.split(entry["command"])
        output = entry.get("output") or args[args.index("-o") + 1]
        if not any(s in output for s in ("ps2_iop.dir", "ps2_runtime.dir")):
            continue
        rel = source.relative_to(tools)
        if source.name in EXTRA:
            if not any((root / rel).is_file() for root in roots[:-1]):
                continue
            names.add(source.name)
        require(source.name not in found, f"Ambiguous host object for {source.name}")
        require(cwd.resolve() == build, f"Stale compile directory {cwd}")
        found[source.name] = (rel, list(args))
    require(names == found.keys(), f"Missing native compiler jobs: {sorted(names - found.keys())}")
    return list(found.values())


def compile_args(roots: list[Path], rel: Path, argv: list[str], source: Path, target: Path):
    args = [v for v in argv if v != "-flto=thin"]
    if len(roots) > 1:
        args = [v for v in args if v not in {"-DPS2_RUNTIME_LOGS=1", "-DPS2X_ENABLE_IOP_RPC_TRACE=1",
                                             "-DPS2X_HAS_FFMPEG=1"}]
        args += ["-Wno-switch", "-DPS2X_ENABLE_IOP_RPC_TRACE=0", "-DPS2X_HAS_FFMPEG=0"]
    for option, dest in (("-o", target), ("-c", source)):
        require(args.count(option) == 1, f"Unexpected command for {rel.name}")
        args[args.index(option) + 1] = str(dest)
    for option, dest in (("-MF", target.with_suffix(".d")), ("-MT", target), ("-MQ", target)):
        if option in args:
            args[args.index(option) + 1] = str(dest)
    args[1:1] = ["-I" + str(root / sub) for root in roots[:-1]
                 for sub in ("ps2xRuntime/include", "ps2xRuntime/src", "ps2xIOP/include", "ps2xIOP/src")
                 if (root / sub).is_dir()]
    for root in roots:
        for sub in (rel.parent, LIB, LIB / "gs", LIB / "Kernel", IOP / "emulator/core", IOP / "emulator", IOP):
            if (root / sub).is_dir():
                args.extend(["-iquote", str(root / sub)])
    return args


def parse_link(line: str) -> list[str]:
    matches = []
    for command in line.split(" && "):
        args = shlex.split(command)
        if "-o" in args and Path(args[args.index("-o") + 1]).name == "ps2EntryRunner":
            matches.append(args)
    require(len(matches) == 1, "Expected a single Ninja C++ link command for ps2EntryRunner")
    return matches[0]


def build_host(roots: list[Path], build: Path, out: Path, overrides: dict[Path, str]):
    require(sys.platform.startswith("linux"), "Use a trusted Linux or WSL Ninja build")
    require(not out.exists() and not any(out.is_relative_to(root) for root in [*roots, build]),
            "Choose a new private output directory outside the project, overlays and build")
    check_elf(build / "ps2xRuntime/ps2EntryRunner", machine=62, elf_class=2, kinds=(2, 3))
    entries = jobs(build, roots[-1], roots)
    require(overrides.keys() <= {rel for rel, _ in entries}, "Missing headless override targets")
    commands = sp.check_output(["ninja", "-C", build, "-t", "commands", "ps2EntryRunner"], text=True)
    link = parse_link(commands.rstrip().splitlines()[-1])
    out.mkdir(parents=True, mode=0o700)
    objects = []
    for rel, args in entries:
        source = selected(roots, rel)
        if rel in overrides:
            source = out / rel.name
            source.write_text(overrides[rel], encoding="utf8")
        target = out / (rel.name + ".o")
        print("Compile native", rel.name, flush=True)
        sp.run(compile_args(roots, rel, args, source, target), cwd=build, check=True)
        objects.append(str(nonempty(target)))
    exe = out / "runner"
    link[link.index("-o") + 1] = str(exe)
    # Place replacements before the original static runtime archives.
    link[1:1] = ["-fuse-ld=lld", "-Wl,--thinlto-cache-dir=" + str(out / "cache"),
                 "-Wl,--thinlto-jobs=2", "-Wl,--threads=4", *objects]
    link.append("-Wl,--wrap=time")
    rsp = out / "link.rsp"
    rsp.write_text(shlex.join(link[1:]) + "\n", encoding="utf8")
    print("Link private host runner", flush=True)
    sp.run([link[0], "@" + str(rsp)], cwd=build, check=True)
    check_elf(exe, machine=62, elf_class=2, kinds=(2, 3))
    print("Ready", exe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True, help="Patched PS2Recomp root")
    parser.add_argument("--build", type=Path, help="Default: <tools>/build")
    parser.add_argument("--out", type=Path, help="New private build directory")
    parser.add_argument("--overlay", type=Path, action="append", default=[],
                        help="Optional native source root. Last overlay wins.")
    parser.add_argument("--check", action="store_true", help="Only check the native source anchors")
    args = parser.parse_args()
    tools = args.tools.resolve()
    roots = [v.resolve() for v in reversed(args.overlay)] + [tools]
    for root in roots:
        require(any((root / d).is_dir() for d in (LIB, IOP)), f"Invalid native root: {root}")
    overrides = prepare(roots)
    if args.check:
        print("Headless anchors and scripted input / VU1 capture interfaces OK. No build performed.")
        return
    require(args.out is not None, "--out is required to compile")
    build_host(roots, (args.build or tools / "build").resolve(), args.out.resolve(), overrides)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, IndexError, KeyError, TypeError, sp.SubprocessError) as exc:
        sys.exit(f"clean_guest_host: {exc}")
