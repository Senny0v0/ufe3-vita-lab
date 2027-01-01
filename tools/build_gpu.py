"""Build an isolated arm-vita-eabi archive from locally installed open shaders.

Usage in WSL: python3 -B tools/build_gpu.py --output "$work/libufe_gpu.a" --smoke-link
Link the resulting archive after caller objects, before -lSceGxm_stub -lSceSysmem_stub.
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import tempfile
from pathlib import Path

from repo_paths import SRC, VITA2D_LICENSE

SHADERS = ("color_v", "color_f", "texture_v", "texture_f")


def sdk_path() -> Path:
    return Path(os.environ["VITASDK"]).resolve()


def run(tool: str, *args, **kwargs):
    exe = sdk_path() / "bin" / ("arm-vita-eabi-" + tool)
    return subprocess.run([str(exe), *map(str, args)], check=True, **kwargs)


def vita2d_shaders(work: Path) -> dict[str, bytes]:
    archives = [
        sdk_path() / "arm-vita-eabi/lib/libvita2d.a",
    ]
    if os.environ.get("UFE_VITA2D_ARCHIVE"):
        archives = [Path(os.environ["UFE_VITA2D_ARCHIVE"]).resolve()]
    archive = next((p for p in archives if p.is_file()), None)
    if archive is None:
        raise FileNotFoundError("Set UFE_VITA2D_ARCHIVE to a local xerpi/libvita2d.a")
    print(f"Using XYZ shaders from {archive}")
    codes = {}
    for name in SHADERS:
        source = "texture_tint_f" if name == "texture_f" else name
        obj = work / f"{source}_gxp.o"
        obj.write_bytes(run("ar", "p", archive, obj.name, capture_output=True).stdout)
        data = work / f"{source}.bin"
        run("objcopy", "-j", ".data", "-O", "binary", obj, data)
        codes[name] = data.read_bytes()
    return codes


def shaders(work: Path, backend: str) -> None:
    xyz = backend == "vita2d"
    if not xyz:raise ValueError("XYZ shaders required")
    codes = vita2d_shaders(work)
    output = [f"#define UFE_TINT_UNIFORM {int(xyz)}"]
    if xyz:
        # Keep the MIT permission notice linked with the shader data even
        # when the calling build uses --gc-sections.
        codes["license"] = VITA2D_LICENSE.read_bytes().replace(b"\r\n", b"\n") + b"\0"
    for name, code in codes.items():
        symbol = "gxm_shader_" + name
        size = len(code)
        if name != "license" and (size < 12 or size > 8192 or code[:4] != b"GXP\x00"):
            raise ValueError(f"Invalid program {symbol}")
        if name != "license" and not size - 3 <= struct.unpack_from("<I", code, 8)[0] <= size:
            raise ValueError(f"Unexpected program length for {symbol}")
        if name.endswith("_v"):
            names = [b"aPosition\x00", b"wvp\x00"]
            if not xyz or name == "color_v":
                names.append(b"aColor\x00")
            if name == "texture_v":
                names.append(b"aTexcoord\x00")
            if not all(parameter in code for parameter in names):
                raise ValueError(f"Unknown vertex shader layout for {symbol}")
        if xyz and name == "texture_f" and b"uTintColor\0" not in code:
            raise ValueError("Unknown texture tint uniform")
        output.append('__attribute__((used,section(".rodata.ufe_gxp")))')
        output.append(f"_Alignas(16) static const unsigned char {symbol}[] = {{")
        output.extend("    " + ", ".join(f"0x{b:02x}" for b in code[i:i + 16]) + ","
                      for i in range(0, len(code), 16))
        output.append("};")
    (work / "ufe_gxp.h").write_text("\n".join(output) + "\n", encoding="ascii")


def build(output: Path, smoke: bool, backend: str = "vita2d", reference: bool = False) -> None:
    if output.suffix != ".a":
        raise ValueError("--output must be a static archive (.a)")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ufe-gxm-") as temp:
        work = Path(temp)
        shaders(work, backend)
        cc = ["-std=gnu11", "-O3", "-mcpu=cortex-a9", "-mfpu=neon",
              "-mfloat-abi=hard", "-ffunction-sections", "-fdata-sections",
              "-Wall", "-Wextra", "-Werror", "-I", SRC, "-I", work]
        if reference:
            cc.append("-DUFE_REFERENCE")
        obj = work / "ufe_gpu.o"
        run("gcc", *cc, "-c", SRC / "ufe_gpu.c", "-o", obj)
        lib = work / "libufe_gpu.a"
        run("ar", "rcs", lib, obj)
        if smoke:
            main = work / "smoke.c"
            main.write_text(
                '#include "ufe_gpu.h"\n'
                'int main(void) { int r=ufe_gpu_init(640,224);\n'
                '#ifdef UFE_REFERENCE\n    uint32_t p[4]; if (!r) r=ufe_gpu_probe(p);\n'
                '#else\n    static uint32_t ui[640*224]; if (!r) r=ufe_gpu_begin(0);\n'
                '    if (!r) r=ufe_gpu_end();\n'
                '    if (!r) r=ufe_gpu_present(ui,640,224,778,544);\n#endif\n'
                '    ufe_gpu_shutdown(); return r; }\n', encoding="ascii")
            run("gcc", *cc, main, lib, "-Wl,--gc-sections", "-lSceGxm_stub", "-lSceSysmem_stub", "-lSceDisplay_stub",
                "-o", work / "smoke.elf")
            if backend == "vita2d" and b"Sergi Granell" not in (work / "smoke.elf").read_bytes():
                raise ValueError("Linked probe is missing the libvita2d notice")
            print("Linked isolated 640x224 GXM probe ELF (not executed).")
        # Publish only the archive after all local validation succeeds.
        output.write_bytes(lib.read_bytes())
    print(f"Built {output} ({output.stat().st_size} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference", action="store_true")
    parser.add_argument("--smoke-link", action="store_true")
    parser.add_argument("--shaders", choices=["vita2d"], default="vita2d")
    options = parser.parse_args()
    build(options.output.resolve(), options.smoke_link, options.shaders, options.reference)
