# Working together · 如何参与

## Are you already porting this title?

Open an issue titled `UFE3 port coordination — <platform>`. Share a public project link if available, the approach you use, and the furthest screen or simulation step you can verify. Mention one concrete task you would like to work on together. Private contact information is unnecessary.

如果你已经在移植奥斗 3，可以直接发 Issue，写明目标平台、技术路线、可复核的进度，以及希望一起解决的一个问题。只需要公开项目链接或技术说明。

## Choose a starting point

- **Hardware exit.** In [handoff-720.patch](patches/handoff-720.patch), follow `intro719::examine` to the guarded stop and compare it with `intro719::Watch`. Report the decision, pad-read count and last draw. Keep RAM contents and addresses private.
- **GXM handoff.** Start with [ufe_gpu_end](src/ufe_gpu.c) and the [synthetic worker test](src/test_worker720.cpp). Measure waiting and pixel copying separately. See the [patch replay and host test](BUILD.md#test-the-worker-without-a-device).
- **VU1.** Test the helpers in [vu_scalar_fast.py](tools/vu_scalar_fast.py) against synthetic inputs before changing the [fold pass](tools/vu_fold.py). Preserve the scalar fallback and per-lane flags.
- **Timing.** Review [the measurement rules](docs/BENCHMARKS.md) and [parser tests](tools/test_analyze.py) before adding a series. Keep [historical data](data/battle.csv) separate from PS Vita measurements.

## Work that can start now

| Topic | First useful contribution | Acceptance check |
|---|---|---|
| Frame-time analysis | Add a short synthetic trace with two changes in one slot, a long stall and a missing guest step | Test last-change counting, elapsed wall time and rejection of incomplete windows |
| VU1 arithmetic | Compare a small, original ARM arithmetic kernel against a scalar reference | Include zeros, denormals, overflow and lane masks. Report differing lanes and the compiler flags |
| GXM rendering | Draw two synthetic, overlapping textured triangles on a small target using code you can share | Compare depth ordering, alpha and palette invalidation with a reference. Report submission and synchronization costs separately |
| Hardware timing | Propose a repeatable way to measure frame changes and real elapsed time on a Vita | Document clocks, scene boundaries and whether sleeps are included. Hardware results belong in their own series |

Any sample geometry or textures must be original. These tasks can be discussed without access to a private game dump or a Vita. Please open a short design issue before contributing third-party code.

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
