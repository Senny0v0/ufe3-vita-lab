# UFE3 Vita Lab

[English](README.md) | [中文](README_zh.md)

A real **PS Vita completed all 128 steps of a scripted 3D fight** in *Ultraman Fighting Evolution 3* (Japanese PS2 release, `SLPS-25441`). Build **02.25 Profile** took **129.48 s**. Combat still advances about one step per second. Our goal is 30 distinct frames per second at normal game speed.

This experimental port uses [PS2Recomp](https://github.com/ran-j/PS2Recomp) and [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) for static recompilation. The native `sceGxm` renderer keeps the 3D color surface on the GPU through composition and display.

## Current status

| PS Vita hardware · 02.25 Profile | Verified result |
| --- | --- |
| Scripted 3D fight | **128 steps in 129.48 s · 0.989 steps/s**. Input handoff at tick 1805, normal exit at 1865. |
| Zero-readback GXM v2 | **0 ms** CPU VRAM color merge. The GPU composites the 3D and CPU layers. |
| App clock readings | **444 / 222 / 166 MHz** for CPU / GPU / XBAR across all 200 samples. |

One hardware run passed the [fight checker](tools/check_fight.py). The rate measures guest progress. Distinct displayed FPS, GPU utilization and full-match stability remain unverified. [Measurement details](docs/BENCHMARKS.md#ps-vita-hardware-0225) · [Test history](PROGRESS.md)

## Where combat time goes

| Hardware stage | Median |
| --- | ---: |
| GS geometry and graphics preparation | **588.8 ms** |
| EE game logic and scheduling | **326.0 ms** |
| VIF1 unpack and VU1 math | **267.6 ms** |
| GXM submission | 38.1 ms |
| Display scaling and presentation | 8.9 ms |
| CPU VRAM color merge | 0 ms |

These are 60 samples at ticks 1722–1781, with no skipped ticks. Work on different threads overlaps. The GXM figure measures submission on the CPU. During combat, CPU core 2 peaked at **98.85%** busy over a sampling interval. The single EE worker accounted for **81.53%** of the four tracked threads’ combined counter deltas.

## Help wanted

1. **[GS graphics preparation](CONTRIBUTING.md#gs-graphics-preparation)** — Separate lock waits from parsing and raster work. Eliminate a CPU fallback, cache color lookup tables (CLUTs) and textures, or batch compatible draws.
2. **[EE execution](CONTRIBUTING.md#ee-execution)** — Profile the single-threaded critical path and move independent work to another core while preserving event order.
3. **[VIF1 and VU1 on ARM NEON](CONTRIBUTING.md#vif1-and-vu1-on-arm-neon)** — Vectorize one unpack or math kernel and compare lane results and flags against the scalar implementation.

[Open an issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new) with the area you want to tackle, a small synthetic test or a measurement plan. You can start with the [offline checks](#quick-start) without a Vita or game files.

## Rendering path

The [v2 patch](patches/native-gxm-v2.patch) pairs 3D geometry with the matching UI and fallback layer. The [GXM renderer](src/ufe_gpu.c) composites both layers and scales the result for the 960 × 544 display using three sets of buffers. A fully changed CPU layer can still cost a 560 KiB upload. HUD occlusion, background gaps, alpha, perspective, fog and lighting remain open problems.

## Quick start

Run these checks from the **repository root** with Python 3.10 or newer. They use only the standard library and need no game files, network, SDK or device.

```sh
python -B tools/test_gxm.py
python -B tools/test_analyze.py
python -B tools/intro_timing.py
python -B tools/analyze.py
```

Both test suites should print `OK`. The historical 02.20 timing report should show 60 entrance updates in 27.677652 seconds. The historical comparison should show a median of 0.962 FPS for build 698.

[Build and patch guide](BUILD.md) · [02.20 source kit](https://github.com/Senny0v0/ufe3-vita-lab/releases/tag/r720-preview.1) · [Source credits](NOTICE.md) · [License](LICENSE)

For a local 02.25 build, supply your own Japanese disc data and the dependencies in the build guide. The tagged 02.20 archive uses the earlier flat layout. Follow its bundled instructions when working from that archive.

## On PS Vita hardware

| Title screen | Character select | Textured 3D entrance |
| :---: | :---: | :---: |
| [![Title screen on a PS Vita](docs/images/vita-title.jpg)](docs/images/vita-title.jpg) | [![Character selection on a PS Vita](docs/images/vita-select.jpg)](docs/images/vita-select.jpg) | [![Textured opponent entering the scene on a PS Vita](docs/images/vita-entrance.jpg)](docs/images/vita-entrance.jpg) |

All three photos show a physical PS Vita. Select a photo to see the full image.

## Credits

Built on [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) and [PS2Recomp](https://github.com/ran-j/PS2Recomp), with shaders from a separately supplied [libvita2d](https://github.com/xerpi/libvita2d) archive. See the [libvita2d license](libvita2d-license.txt).

This independent project has no official affiliation with Sony, the game’s rights holders or the upstream maintainers. It distributes no game assets, generated game code, console modules, keys or installable game.

---

> Tooling note: Developed with AI-assisted tooling (OpenAI Codex). The 02.25 profile build was tested on Vita3K and PS Vita hardware.
