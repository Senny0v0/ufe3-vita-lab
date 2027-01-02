# Working together · 如何参与

## Are you already porting this title?

Open an issue titled `UFE3 port coordination — <platform>`. Share a public project link if available, the approach you use, and the furthest screen or simulation step you can verify. Mention one concrete task you would like to work on together. Private contact information is unnecessary.

如果你已经在移植奥斗 3，可以直接发 Issue，写明目标平台、技术路线、可复核的进度，以及希望一起解决的一个问题。只需要公开项目链接或技术说明。

## Choose a starting point

The [02.25 hardware measurements](docs/BENCHMARKS.md#ps-vita-hardware-0225) cover one 128-step fight. Use the [host tests](BUILD.md#test-the-worker-without-a-device) for correctness. A synthetic benchmark and a clear hypothesis are useful even without a Vita.

### GS graphics preparation

**588.8 ms median.** Start in the [native v2 patch](patches/native-gxm-v2.patch) at `GS::processGIFPacket` and `GS::processNativePackedGIFPacket`. Both scopes include the state lock. Separate time waiting for that lock from GIF parsing, geometry preparation and CPU fallback work. Report counts and timings before choosing a change.

- Eliminate one CPU fallback, cache a color lookup table (CLUT) or decoded texture, or batch adjacent compatible draws.
- Use original test geometry and palettes. Check palette invalidation, alpha ordering and buffer lifetime across three slots. Compare draw counts and fallback counts on the same input.

### EE execution

**326.0 ms median.** Trace the [EE scheduler and dispatch path](patches/native-gxm-v2.patch) near `ufeDispatchTarget`. Identify one dependency that serializes the worker. Measure dispatch, waits and runnable work separately before offloading an independent task to another core.

- Test with delayed consumers using [test_worker720.cpp](src/test_worker720.cpp). Verify FIFO ordering, event visibility and completion with lost wakeups.
- Compare wall time and worker counters. Keep the guest event order, correct input handoff and scheduled exit. Include failed runs.

### VIF1 and VU1 on ARM NEON

**267.6 ms median.** Start with a single unpack format in [ufe_stream.h](src/ufe_stream.h) or a math operation from [vu_scalar_fast.py](tools/vu_scalar_fast.py). Implement a Cortex-A9 NEON path with a portable scalar reference.

- Use synthetic inputs covering unaligned tails, signed zeros, subnormals, overflow and partial lane masks. Compare lane results and flags where applicable.
- Extend [test_stream.cpp](src/test_stream.cpp) for unpack changes. Report the compiler flags, iterations, throughput and any disagreement with the reference.

[Open a focused issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new) with the target, baseline and proposed test. Check with maintainers before including third-party code.

## Reporting one experiment

1. Name the build and one isolated change. Describe the scene, control sequence, measurement window, and whether the host was capped.
2. Report the number of independent launches, median, full range, per-run P95, game steps/s and observed defects. Include a control run. Keep diagnostic runs that suppress rendering separate.
3. For changes to source or documentation, run all four checks from the repository root and explain any change to existing results.

```sh
python -B tools/test_gxm.py
python -B tools/test_analyze.py
python -B tools/intro_timing.py
python -B tools/analyze.py
```

## Keep reports small and safe

Use aggregate numbers or synthetic tests. Do not attach disc images, extracted game files, generated game code or microprograms, game binaries, install packages, private SDKs, memory dumps, raw logs, credentials, device IDs or personal paths. The allowlist in this checkout keeps unrelated files out of ordinary Git adds. Review the staged file list before committing.

每个实验只改一个变量。请注明真机或模拟器、输入区间、帧数口径和已知缺陷，分别报告游戏推进速度和画面更新速度。禁止提交游戏资源、运行包、原始日志、设备信息和账户凭据。
