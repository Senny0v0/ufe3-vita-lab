# Source credits and license

This directory contains the source changes through build 02.25, including the 02.20 baseline. The new changes and build utilities here are distributed under the [GNU General Public License, version 3](LICENSE), without warranty. Existing copyright notices, license grants and additional permissions on upstream files remain in effect.

| Source | Contributions used here |
| --- | --- |
| [idiazraz/ufe3-recomp at 88d0e29](https://github.com/idiazraz/ufe3-recomp/tree/88d0e29cf0272bffe5d0e849a9c6937e44d40c68) | Project-specific build workflow, runtime patch, ERX tools and VU1 emitter. This bundle includes adaptations to the emitter helpers and runtime |
| [ran-j/PS2Recomp at c5a9d02](https://github.com/ran-j/PS2Recomp/tree/c5a9d02573410a2085a4b4b831b0b68ba3515440) | Runtime, IOP and CMake sources used as the base of the native source layers |
| [xerpi/libvita2d](https://github.com/xerpi/libvita2d) | The private build reads four GXM programs from a locally supplied static archive. The [MIT notice](libvita2d-license.txt) stays with the shaders in local builds. This source bundle contains no shader binaries |
| [PCSX2 at 81526d4](https://github.com/PCSX2/pcsx2/tree/81526d4) | IPU decoder code adapted in the upstream project patch. See the original headers and the `THIRD_PARTY.md` produced by that patch |

SPDX-FileCopyrightText: 2002-2026 PCSX2 Dev Team. The upstream `IPU_MultiISA.cpp` header specifies GPL-2.0-or-later. Its mpeg2dec-derived functions credit Michel Lespinasse (2000–2002) and Aaron Holtzman (1999–2000). The `yuv2rgb.cpp` and `ipu_compat.h` headers carry GPL-3.0-or-later notices. `ipu_compat.h` credits the 2026 PS2Recomp contributors. Applying these patches preserves the original file headers.

The changes adapt ARM build options, startup and thread stacks, controller input, the direct presenter, EE scheduling, IOP services, IPU paths, VIF/GIF processing, CPU rasterization, GXM worker synchronization, entrance diagnostics and VU1 code generation. The build instructions use separately supplied toolchains, dependencies, modules and local disc inputs. This source license grants no rights to those independent materials. Names and trademarks belong to their respective owners. This is an independent project.
