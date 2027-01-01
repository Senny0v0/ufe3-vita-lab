# UFE3 Vita Lab · 奥特曼格斗进化 3 × PS Vita

**真机已经从标题画面走到选人，怪兽也带着贴图登场了。下一步，争取在掌机上打出第一拳。**

Ultraman Fighting Evolution 3 · ウルトラマン Fighting Evolution 3 · 奥斗 3 · SLPS-25441

| 平台 | 已经看到的画面 | 当前进展 |
|---|---|---|
| PS Vita 真机 | 标题、主菜单、选人、带贴图的 3D 登场 | 02.20 登场尾段约 **2.17 帧/秒**，本轮在正式交手前提前退出。02.23 调试版已安装，等待真机复测 |
| 限速 Vita3K | 选人、开战、攻击与受击 | 02.23 复测完成 128 个对战步，约 **0.97 帧/秒**，测试脚本已跑完 |

02.20 在首次有效 3D 绘制之前有约 5 秒达到了 **16.43 次更新/秒**。进入 3D 登场后，尾段降到 **2.17 次更新/秒**。两段都早于正式交手。目标是在正常游戏速度下每秒显示 30 张新画面。**真机完整对战尚未验证。**

[下载 02.20 源码与测试工具](https://github.com/Senny0v0/ufe3-vita-lab/releases/tag/r720-preview.1) · [实机与模拟器进度记录](PROGRESS.md) · [本地构建](BUILD.md) · [参与协作](CONTRIBUTING.md)

On PS Vita, the title screen, menu, character selection and textured 3D entrances are visible. A full fight on hardware is still unverified. A capped Vita3K test completed a 128-step fight segment. **The public source kit targets 02.20.** The 02.23 diagnostics are still local.

本仓库的公开构建基线已更新到 **02.20**，提供运行时补丁、构建脚本、GXM 代码和匿名化测量数据。02.23 仍在本地调试。请自备日版原盘和构建依赖。这里不提供游戏数据、转换后的游戏程序、掌机模块、安装包或存档。

## Contributors · 共创者

这项移植由 [Senny0v0](https://github.com/Senny0v0) 和 [GPT（OpenAI Codex）](https://github.com/codex) 共同推进。

| 共创者 | 分工 |
|---|---|
| **Senny0v0** · 项目发起人 | 确定移植方向和性能目标，在 PS Vita 上实测，拍摄画面并反馈问题 |
| **GPT（Codex）** · AI 共创助手 | 参与运行时代码和测试脚本开发，分析崩溃与帧耗时，整理技术文档并制作宣传片 |

Senny0v0 leads the project and tests on PS Vita. GPT, through OpenAI Codex, helps write code, investigate performance and document the results.

上游项目及其作者的贡献见[源码与许可说明](NOTICE.md)。

## 公开构建基线 · 02.20

- [线程与登场补丁](handoff-720.patch)将图形命令和完成通知分开，唤醒后重新确认工作进度。新增登场时的回调检查、停滞检测和合并写入的诊断记录。与 [02.14](https://github.com/Senny0v0/ufe3-vita-lab/releases/tag/r714-preview.1) 相比，模型、贴图、着色器和渲染分辨率保持不变。

- [渲染器](ufe_gpu.c)使用 PSV 的 GXM 画符合条件的带贴图和深度的三角形。启动时验证清屏、深度、纹理和第二次读回，绘制失败会停止并记录。游戏的 EE 执行、VU1 计算、图形命令整理、部分特效和界面仍使用 CPU。
- [原生接入补丁](native-gxm.patch)把同一场景中符合条件的绘制放进同一个深度缓冲，避免后绘制的背景盖掉角色。当前仍有背景缺口、光照、雾、透明边缘和纹理透视问题。几何变换和颜色回读仍需优化。
- 测试脚本会尝试自动选人和开打。限速模拟器能走到手动输入阶段，约 60 个游戏步后自动退出。当前版本供开发测试，尚不适合正常游玩。

### 02.20 固定场景对照

限速 Vita3K 两轮均完成第 1668 至 1795 步的对战段，分别用时 134.428 秒和 135.596 秒，约为每秒 0.952 和 0.944 步。两次都在第 1800 步交还手柄，在第 1860 步结束。结果落在 02.14 的波动范围内，暂时看不出稳定提速。[查看真机与模拟器的测量区间](PROGRESS.md)

### Vita3K GXM validation · 02.14 历史对照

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
python -B intro_timing.py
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

如果你也在做这个移植，欢迎[发一个 Issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new)聊聊平台、进度和遇到的问题。也欢迎交流 ARM 上的 VU1 计算、GXM 渲染和真机复测。请只提交自己有权分享的技术资料，别上传游戏文件、生成代码、密钥或原始设备日志。

The project builds on the work of [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) and [PS2Recomp](https://github.com/ran-j/PS2Recomp). This independent project has no official affiliation with the game owners, Sony or the upstream maintainers. The upstream projects specify their own licenses. No game assets are included.
