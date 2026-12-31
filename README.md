# UFE3 Vita Lab · 奥斗 3 PSV 移植实验

**02.14 · 3D battle prototype · 需要 GXM 的对战测试版**

Ultraman Fighting Evolution 3 · ウルトラマン Fighting Evolution 3 · 奥特曼格斗进化 3 · SLPS-25441

> **PS Vita 真机进度**　主菜单已确认可以正常使用。3D 对战的真机测试还没跑完，实际帧率和稳定性仍待确认。
>
> **Vita3K 模拟器进度**　02.14 限速测试已进入 3D 对战，双方角色可见，完成了连续 128 个游戏步的测量。下文的对战数据均来自模拟器。

On PS Vita hardware, the main menu works. The 3D battle test is still in progress. The capped Vita3K build reached a scripted fight and completed the 128-step measurement. Our goal is 30 distinct frames per second at normal game speed.

本仓库提供原生运行时补丁、构建脚本、GXM 代码和匿名化的历史测量数据。需要自备日版原盘和本地依赖。这里没有游戏数据、转换后的游戏程序、掌机模块、可安装包或存档。请勿通过 Issue 或 PR 上传这些文件。

**也在做这个移植？** 欢迎[发一个 Issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new) 说明你的平台、技术路线、已经跑到的位置和想一起解决的问题。当前最需要能分析模型变换、VU1、PSV 图形管线或做真机复测的伙伴。See [how to contribute](CONTRIBUTING.md).

## 目前到了哪一步

- [渲染器](ufe_gpu.c)使用 PSV 的 GXM 画符合条件的带贴图和深度的三角形。启动时验证清屏、深度、纹理和第二次读回，绘制失败会停止并记录。游戏的 EE 执行、VU1 计算、图形命令整理、部分特效和界面仍使用 CPU。
- [原生接入补丁](native-gxm.patch)把同一场景中符合条件的绘制放进同一个深度缓冲，避免后绘制的背景盖掉角色。当前仍有背景缺口、光照、雾、透明边缘和纹理透视问题。几何变换和颜色回读仍需优化。
- 测试应用会自动完成选人和开打，随后开放约 60 个游戏步的手动输入，再自动退出。当前用途是验证移植和测量，尚不适合正常游玩。

### Vita3K GXM validation · 模拟器固定场景监测

| 测试条件或指标 | 首轮结果 |
|---|---|
| 版本 | 02.14 的独立限速构建，固定日期种子，Vulkan 1×，VSync 开启 |
| 限制 | 进程 1.5 个逻辑核，工作线程目标占空比 22.5% |
| 对战区间 | 第 1668 步至第 1796 步之前，无缺步，128 张不同画面 |
| 实测 | 159.243 秒，0.804 张新画面/秒，P95 间隔 1867 毫秒 |
| GXM | 128 个场景，6,682 次纹理绘制，1,315,357 个三角形，失败 0 次 |
| 每步提交到读回的耗时中位数 | 14.45 毫秒，包含线程、内存复制和同步 |
| 电脑负载 | 按该进程采样 273 次，CPU 平均 0.307 个逻辑核，最忙 GPU 引擎平均 0.28% |

同一程序把线程目标降到 15% 后，128 步用时 198.29 秒，平均 0.646 张新画面/秒。恢复 22.5% 档复测，用时 125.60 秒，平均 1.019 张新画面/秒。三次监测的每步绘制计数和覆盖像素数一致，三个固定时刻的画面逐字节相符。限速等待约占 22.5% 档工作线程时间的 77.5%，15% 档的 85%。

The same 22.5% setting produced 0.804 and 1.019 new frames/s across two runs. The 15% setting was tested once. A single result is sensitive to scheduling and host memory pressure. These measurements describe a workload on a PC. They do not measure a Vita's GPU occupancy or predict hardware frame rate. The local device build omits the lab pacing, frame captures and fixed seed. This repository supplies the device build path. The older CSV below covers a separate series.

## Getting started · 从这里开始

- [BUILD.md](BUILD.md) covers the source layers, toolchain, private build and test controls. [本地输入准备](clean_guest.md)说明如何在仓库之外处理自备原盘。
- [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE) identify source credits and licensing. The local renderer uses a separately supplied libvita2d archive and preserves its [MIT notice](libvita2d-license.txt).

Run these offline checks with Python 3.10 or newer. They use the standard library. No disc or device is required. The last command reproduces the historical table from [battle.csv](battle.csv).

~~~sh
python -B test_gxm.py
python -B test_analyze.py
python -B analyze.py
~~~

### Vita3K series 1 · 模拟器首轮对战

Each build changed one part of the control. Each row reports medians over three independent launches. The range covers all three runs. P95 is the median of each run's 95th percentile gap between changed images.

| Build | Change · 单项变化 | FPS | Range | P95 ms | vs 688 |
|---|---|---:|---:|---:|---:|
| 688 | Control · 基线 | 0.831 | 0.800–0.908 | 1585 | — |
| 691 | Palette reads · 调色板读取 | 0.801 | 0.755–0.823 | 1650 | −3.65% |
| 696 | Command grouping · 几何包合并 | 0.806 | 0.753–0.863 | 1535 | −2.99% |
| 697 | Coarser sampling · 大三角形低采样 | 0.779 | 0.637–0.816 | 1667 | −6.29% |
| 698 | Scalar VU1 math · VU1 浮点处理 | **0.962** | 0.813–1.001 | 1366 | **+15.79%** |

The controller script ends at tick 1779 in this series. Limiting every run to the first 111 scripted ticks still gives 698 a **15.32%** median advantage. The ranges overlap. Treat the ranking as a working choice. The three-run comparison cannot establish a reliable hardware speedup.

首轮是移植前期的独立测试。当前 GXM 版本使用 698 的 VU1 标量浮点实现，采用不同的图形路径、输入保护和监测方式。跨系列的单次结果不适合用于推断加速比。

## Measurement contract · 测量口径

- The historical first series used recompiled EE code, VIF1 transfers, VU1 AOT math, GIF packets and a CPU GS renderer.
- The historical CSV comes from an ARM application under Vita3K. The process was capped at 1.5 host logical cores and the game worker was budgeted at 225/1000 duty. Intentional waits count toward wall time. This is an approximate comparative load, with no cycle-accurate mapping to a 500 MHz CPU, 222 MHz GPU or 166 MHz XBAR.
- The same fight uses PL_00 and PL_24. Count changed RGB submissions in distinct virtual display slots from step 1668 inclusive to 1796 exclusive. The row at 1796 supplies the elapsed-time boundary. The 111-step check ends at 1779. A menu, a duplicate frame or a virtual refresh alone earns no credit.
- `series` and `run` identify a launch within a series. `variant` identifies the build. `tick` is the guest step. `us` is time since step 1668. `rgb_changed` marks a frame change. `slot` groups changes sharing a display slot, with 0 reserved for no change or the end boundary. `flags` is a bit mask. Bit 1 records virtual display clock drift, 2 indicates a low host-memory warning during the run, and 4 marks missing samples in the earlier selection interval. All compared fight windows are complete.
- [analyze.py](analyze.py) measures new images and guest steps separately. It uses the last change per slot and nearest-rank P95 for gaps. Compare builds within one series. Different hardware or test routes need separate baselines.

## Collaboration · 协作

Working on a related port? Share the platform, stage reached and a link to your own project in an issue. We welcome reviews of the analysis, reproducible VU1 arithmetic tests and small PS Vita GXM experiments. See [contribution notes](CONTRIBUTING.md) for the current questions.

如果你也在做这个游戏的移植，欢迎通过 Issue 交流进度，特别是 ARM 上的 VU1 计算、GXM 渲染和真机测量。请只提交自己有权分享的技术资料，别上传游戏文件、生成代码、密钥或原始设备日志。

The project builds on the work of [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) and [PS2Recomp](https://github.com/ran-j/PS2Recomp). This independent project has no official affiliation with the game owners, Sony or the upstream maintainers. The upstream projects specify their own licenses. No game assets are included.
