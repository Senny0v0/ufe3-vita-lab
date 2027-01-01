# UFE3 Vita Lab

[English](README.md) | [中文](README_zh.md)

**Experimental branch · GXM v2 (02.25).** The [capped Vita3K profile](docs/BENCHMARKS.md) completed 128 scripted fight steps. One of two fast runs stopped on a missing EE entry. The 02.24 Vita run ended during entrance. Hardware testing of 02.25 is pending. See the [build instructions](BUILD.md#compare-on-hardware). The rest of this page describes the baseline.

An experimental PS Vita port of the PS2 game *Ultraman Fighting Evolution 3* (`SLPS-25441`).

The runtime uses [PS2Recomp](https://github.com/ran-j/PS2Recomp) and [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) for static recompilation and native `sceGxm` for 3D rendering.

## On PS Vita hardware

| Title screen | Character select | Textured 3D entrance |
| :---: | :---: | :---: |
| [![Title screen on a PS Vita](docs/images/vita-title.jpg)](docs/images/vita-title.jpg) | [![Character selection on a PS Vita](docs/images/vita-select.jpg)](docs/images/vita-select.jpg) | [![Textured opponent entering the scene on a PS Vita](docs/images/vita-entrance.jpg)](docs/images/vita-entrance.jpg) |

All three photos show a physical PS Vita. Select a photo to see the full image.

## Current status

| Platform and build | Last verified milestone | Measured speed |
| --- | --- | --- |
| **PS Vita · 02.20** (public) | Title, menu, character select and textured 3D entrance. The run exited before combat. | **2.17 FPS** over the last 60 entrance updates |
| **Capped Vita3K · 02.23** (local diagnostic) | Completed a 128-step fight segment with attacks and hit reactions. Hardware retest pending. | **0.97 FPS** across that segment |

**Our goal is playable combat at 30 FPS on PS Vita.** We have no hardware combat FPS yet. The two rows measure different scenes. See [test progress](PROGRESS.md) and [benchmarks](docs/BENCHMARKS.md) for the 02.20 emulator runs and counting rules.

## Architecture and known bottlenecks

- **CPU.** The Vita runs statically recompiled Emotion Engine (EE) code and ahead-of-time VU1 code. [Scalar floating-point helpers](tools/vu_scalar_fast.py) handle operand normalization, result flags and lane masks. Geometry transforms and graphics command preparation still consume CPU time.
- **GPU.** The [GXM integration](patches/native-gxm.patch) routes eligible textured triangles with depth testing to a 640 × 224 offscreen target. The CPU still draws parts of the HUD and effects. Background gaps, lighting, fog, alpha edges and texture perspective need work.
- **Frame handoff.** [`ufe_gpu_end`](src/ufe_gpu.c) finishes the scene, waits for the GPU and copies color data back. The [worker](patches/handoff-720.patch) must finish readback before it releases the buffer. We need separate timings for submission, waiting and copying.
- **Hardware blocker.** A null indirect call near the end of the entrance triggered a guarded stop. Another run stalled on a white transition. The capped emulator completed the fight route. We have yet to isolate the first point where the two platforms diverge.

## Quick start

Run these checks from the **repository root** with Python 3.10 or newer. They use only the standard library and need no game files, network, SDK or device.

```sh
python -B tools/test_gxm.py
python -B tools/test_analyze.py
python -B tools/intro_timing.py
python -B tools/analyze.py
```

Both test suites should print `OK`. The timing report should show 60 entrance updates in 27.677652 seconds. The historical comparison should show a median of 0.962 FPS for build 698.

[Build and patch guide](BUILD.md) · [02.20 source kit](https://github.com/Senny0v0/ufe3-vita-lab/releases/tag/r720-preview.1) · [Source credits](NOTICE.md) · [License](LICENSE)

For a local build, supply your own Japanese disc data and the dependencies in the build guide. The tagged 02.20 archive uses the earlier flat layout. Follow its bundled instructions when working from that archive.

## Help wanted

| Area | A useful first contribution |
| --- | --- |
| PS Vita pre-fight exit | Compare the last successful draw, pad reads and `intro-null-call` decision across hardware runs. Separate a guarded stop from the 60-second stall detector. |
| GXM readback and synchronization | Time `sceGxmFinish` and the color copy separately on a synthetic scene. Check pixel equality and buffer lifetime with delayed completion. |
| ARM / NEON VU1 math | Compare a candidate kernel with the scalar reference using signed zeros, subnormals, overflow and partial lane masks. Report bit and flag mismatches. |

See [how to contribute](CONTRIBUTING.md) or [open an issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new). Include the build, platform, scene and a reproducible observation. Share only synthetic inputs and aggregate measurements.

## Credits

Built on [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) and [PS2Recomp](https://github.com/ran-j/PS2Recomp), with shaders from a separately supplied [libvita2d](https://github.com/xerpi/libvita2d) archive. See the [libvita2d license](libvita2d-license.txt).

This independent project has no official affiliation with Sony, the game’s rights holders or the upstream maintainers. It distributes no game assets, generated game code, console modules, keys or installable game.

The verification standard below applies to public builds. Local experiments such as 02.23 are tracked separately.

> Tooling note: Developed with AI-assisted tooling; all builds are verified on Vita3K and PS Vita hardware.
