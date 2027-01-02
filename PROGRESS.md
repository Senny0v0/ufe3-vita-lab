# Hardware progress · 真机进展

[Project overview](README.md) · [Hardware measurements](docs/BENCHMARKS.md#0226-real-hardware-deep-profile) · [中文首页](README_zh.md) · [Help wanted](CONTRIBUTING.md#choose-a-starting-point)

## 02.26 deep profile on PS Vita

**128/128 combat steps completed in 117.227 s (1.092 steps/s)** with no synchronization signal errors or early exits. The median step took 838.17 ms and P95 reached 1,431.68 ms. App readings were 444 / 222 / 166 MHz for CPU / GPU / XBAR. This was one experimental hardware run. The public build on `main` stays at 02.25.

| Where to start | Hardware evidence | What to test |
| --- | --- | --- |
| VU1 `0x00002C80` · `936c3474` | 96.08% of attributed VU1 time, 190.58 ms/step on average | Native C++ and ARM NEON against the scalar reference |
| Texture / CLUT and raster fallback | 168.56 ms median texture preparation, 713.93 ms P95 CPU rasterization | Reduce repeated uploads and isolate expensive fallback draws |
| EE and PATH1 | Three entries account for 39.91% of EE self time. Lock and queue waits reach 196.20 ms P95 | Measure dispatch costs and queue contention independently |

[Full hardware breakdown](docs/BENCHMARKS.md#0226-real-hardware-deep-profile) · [How to contribute](CONTRIBUTING.md)

## 02.25 on a physical PS Vita

The native GXM v2 profile completed **128 scripted 3D fight steps in 129.48 s (0.989 steps/s)** on one PS Vita. The checker validated 129 consecutive submission boundaries at ticks 1668–1796, input handoff at 1805 and a normal stop at 1865. This establishes a complete test segment. Playable speed, full matches and repeatability remain open.

| Build | Evidence from hardware |
| --- | --- |
| 02.20 | One run stalled on a white transition. Another reached a textured entrance, then stopped at an empty callback. The last 60 entrance updates ran at 2.17 FPS. |
| 02.24 | An earlier run stopped after tick 1582. In a later run, input progress stalled at 1666 while submissions continued. Neither produced a valid combat window. |
| **02.25 Profile** | GXM kept 3D color on the GPU, with **0 ms CPU color merge**. All 200 app samples read **444 / 222 / 166 MHz** for CPU / GPU / XBAR. Startup logging failed, so bus speed and setter results remain unknown. |

The biggest costs in the 60-sample combat window were GS graphics preparation (**588.8 ms**), EE execution (**326.0 ms**) and VIF1/VU1 math (**267.6 ms**). GXM submission took **38.1 ms** and display work **8.9 ms**. These per-stage medians can overlap. CPU core 2 reached **98.85%** busy during one sampled interval. GPU utilization was not measured.

### Next hardware checks

1. Repeat the same route at fixed settings and record both completions and early exits. Verify distinct displayed images separately from the submission count.
2. Use the 02.26 breakdown to test one VU1, texture or fallback change per run. Compare both the median and P95 over the same 128 steps.
3. Recheck the fast build separately. Earlier capped Vita3K trials exposed an intermittent stall and an unresolved EE entry. Emulator results cannot predict a Vita frame rate.

## 真机记录

02.26 深度计时实验在真机上完成 128/128 步对战，耗时 **117.227 秒**，平均 **1.092 步/秒**。单步中位数为 838.17 ms，P95 为 1,431.68 ms。VU1 入口 `0x00002C80` 占已归因 VU1 耗时的 96.08%。贴图与调色板准备的中位数为 168.56 ms，CPU 回退绘制的 P95 达 713.93 ms。主分支构建仍为 02.25。

02.25 计时版在真机上跑完了 128 步脚本对战，耗时 **129.48 秒**，平均 **0.989 步/秒**。第 1805 步交还手柄，第 1865 步正常退出。CPU、GPU、XBAR 的应用读数为 **444 / 222 / 166 MHz**，CPU 颜色合并耗时为 **0 ms**。仍需复测稳定性和实际显示帧率。

预告片前半段使用 PS Vita 真机实拍，展示标题、选人和带贴图的 3D 登场。交手和受击截帧来自限速 Vita3K。预告片的剪辑速度不能代表真机性能。目标仍是正常游戏速度下的 30 FPS。

### 为什么同一版会出现十几帧和两帧

02.20 越过白色过场的那一轮，启动后第 100.032 到 105.024 秒，显示更新计数从 654 增加到 736。4.992 秒内有 **82 次独立更新**，平均每秒 **16.43 张新画面**。首次有效 GXM 三维绘制在约 107.81 秒才出现。这段数据只能说明当时的更新速度，无法据此确定具体菜单页。

随后进入带贴图的怪兽登场镜头。以下统计取画面记录第 1509 到 1569 步之间的时间差。在这 60 次连续更新中，每次可见的画面变化都有独立的刷新时隙和非空的三维绘制记录。耗时 **27.678 秒**，平均每秒 **2.168 张新画面**。间隔中位数为 467.126 毫秒，P95 为 483.739 毫秒。这里统计的是登场镜头，无法据此给出掌机对战帧率。

[复算脚本](tools/intro_timing.py)使用前段的计数差和时长、登场尾段的 60 个相邻时间差，以及两轮限速模拟器的对战耗时。运行无需游戏文件或掌机。它可以重算统计值，无法单独证明某帧的画面内容。

~~~sh
python -B tools/intro_timing.py
~~~

PSVshellPlus 浮窗中 FPS 旁边的百分比取自 CPU 统计。GXM 提交、同步和颜色读回的耗时也无法直接换算为硬件 GPU 使用率。当前没有可靠的真机 GPU 忙碌率读数。

## 电脑上的限速测试

预告片的对战截帧来自 [02.14 固定场景](docs/BENCHMARKS.md#0214-gxm-reference)。02.20 和 02.23 在同一场景下都能完成这条路线。[限速设置与历史对照](docs/BENCHMARKS.md)说明了主机负载和取样方式。这个条件用于对照，不会精确复现掌机性能。

### 02.20 公开版本对应的限速测试

第 1668 步开始，到第 1796 步的边界为止，共 128 步。两轮分别用时 134.428396 秒和 135.595904 秒，平均每秒 0.952 步和 0.944 步。两轮各有 373 条绘制记录与 02.14 对照一致，三个关键时刻的画面逐字节一致。两轮均在第 1800 步交还手柄，第 1860 步结束。上述结果不能用来估计掌机实战速度。

### 02.23 本地调试版

- 首轮显示了 128 次独立更新，耗时 123.828 秒。51 次输入采样中有一次与游戏时钟相差一步，这一轮只用来核对画面和流程。
- 复测时 54 次输入采样均与游戏时钟对齐。128 次独立更新耗时 131.728 秒，约 **0.972 帧/秒**。第 1800 步交给手柄，第 1860 步正常结束。
- 两轮各有 373 条绘制记录与基准匹配，三处关键画面也逐字节一致。这两次限速测试没有触发当时真机遇到的空回调。测试期间电脑也在处理预告片素材，不能据此推算版本提速。
