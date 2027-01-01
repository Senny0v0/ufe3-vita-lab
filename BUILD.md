# Build the PS Vita 02.20 test runtime · 真机构建

Start in the **repository root**. For the offline checks, use [Quick start](README.md#quick-start). To replay the patches, use the two pinned checkouts below. A full build also requires your own Japanese release, locally captured VU1 inputs, VitaSDK, libvita2d and five local runtime modules. Keep all generated files outside this repository.

这里提供 **02.20 真机测试版的运行时差分与构建工具**。目标是复现这一版的代码和控制流程。这条路线要求 PSV 的 GXM 通过启动自检。对战中符合条件的纹理和深度三角形交给 GPU。CPU 仍负责 EE 静态重编译代码、VU1 预编译代码、图形命令、部分效果和 HUD。渲染器使用 640×224 目标。透视、光照、雾效和透明边缘的结果仍有差异，不能保证所有角色和地图正确。GXM 检查失败会记录并结束测试。

## Check the source layers · 源码验证

在本目录用 Python 3.10 或更新版本运行。此步骤无需原盘或工具链。

```sh
python -B tools/test_gxm.py
python -B tools/test_analyze.py
python -B tools/intro_timing.py
python -B tools/analyze.py
```

测试核对补丁摘要、目标路径、控制器路线、1 MiB 工作线程栈、强制 GXM 入口及采集日志检查器。若已有下表中的两份源码，可在 Linux 独立回放所有原生补丁，无需编译器、掌机模块或原盘。

| 本地目录 | 固定版本 |
| --- | --- |
| `$game` | [idiazraz/ufe3-recomp · 88d0e29](https://github.com/idiazraz/ufe3-recomp/tree/88d0e29cf0272bffe5d0e849a9c6937e44d40c68) |
| `$game/tools/PS2Recomp` | [ran-j/PS2Recomp · c5a9d02](https://github.com/ran-j/PS2Recomp/tree/c5a9d02573410a2085a4b4b831b0b68ba3515440) |

Use the checkout commands in [step 1](docs/clean_guest.md) to set `game` and `work`. You can stop after checking out both revisions for a source-only replay. If you already have them, point `game` at your ufe3-recomp checkout and set `work` to a separate private directory. Run this command from the lab root.

```bash
python3 -B tools/native_gxm.py --root "$game" --work "$work/arm-gxm-720"
```

`$work` 为私有工作区，`$game` 和 `$work/arm-gxm-720` 应为分开的目录。首次使用新目录，之后可重用同一个已校验目录。不要把这些目录放进公开仓库。

### Patch order and working directories

[tools/native_gxm.py](tools/native_gxm.py) invokes `git apply --check` before each application. Each patch path starts at the **PS2Recomp source root**, with `ps2xRuntime/` and `ps2xIOP/` as siblings. Keep the paths inside the diffs unchanged.

1. The tool extracts pinned native sources to a temporary `native/` tree. It applies the selected parts of the upstream `$game/patches/ps2recomp.patch` there, then [vita-runtime.patch](patches/vita-runtime.patch).
2. It copies the selected files into a separate temporary `profile/` tree with the same relative paths. There it applies [battle-710.patch](patches/battle-710.patch), [native-gxm.patch](patches/native-gxm.patch) and [handoff-720.patch](patches/handoff-720.patch), in that order.
3. Once the fingerprints match [tools/native.json](tools/native.json), the two trees become `$work/arm-gxm-720/native` and `$work/arm-gxm-720/profile/source`. Do not apply the patches again in these directories or in the lab checkout.

| 文件 | 检查内容 |
| --- | --- |
| [native_gxm.py](tools/native_gxm.py) | 从固定 Git 对象只读取白名单内的原生源码，再应用上游项目补丁的对应部分。工具仓库中已有的二进制模块不参与源码回放 |
| [vita-runtime.patch](patches/vita-runtime.patch) | 26 处文件改动，将上游运行时变为 01.18 的 ARM 基线。包括 CMake、启动、内存、调度、手柄和软件绘图 |
| [battle-710.patch](patches/battle-710.patch) | 12 个 C++ 文件和 5 个头文件，包含对战输入、工作线程、绘图、IPU 和 VU1 运行时优化 |
| [native-gxm.patch](patches/native-gxm.patch) | 在 710 中间层上加入 02.14 的 GXM 对战绘制、渲染校验和按键进度保护 |
| [handoff-720.patch](patches/handoff-720.patch) | 在 02.14 层上改动 5 个文件，更新线程唤醒、回调检查、停滞检测和诊断记录。最终覆盖层共 12 个 C++ 文件和 9 个头文件或包含文件 |
| [ufe_gpu.c](src/ufe_gpu.c) 和 [build_gpu.py](tools/build_gpu.py) | GXM 离屏绘制及本地着色器构建。运行前验证清屏、深度和纹理 |
| [native.json](tools/native.json) | 每个目标的补丁前后 SHA-256 和各层目录摘要。新增文件的原摘要为 `null`。文本使用 LF，旧头文件末尾多余的孤立回车已忽略 |
| [display.cpp](src/display.cpp) 和 [manual_keys.h](src/manual_keys.h) | 直接显示、手柄采样及按键短按保留。省去实验室限速、预览和录像分支 |
| [build_gxm.py](tools/build_gxm.py) 和 [link_gxm.py](tools/link_gxm.py) | ARM 构建、替换原生对象、VU1 生成和链接、本地打包及归档校验 |

### Test the worker without a device

After replay, use a host C++20 compiler to test FIFO ordering and GPU mailbox completion with lost and coalesced wakeups. The [test](src/test_worker720.cpp) supplies its own semaphore implementation and needs no game files or SDK.

如需独立验证线程交接，在本目录重放补丁后使用支持 C++20 的主机编译器运行合成测试。它会模拟信号丢失、合并、超时与事件不可用，检查队列顺序、同步屏障和返回值。测试不需要掌机。

```bash
g++ -std=c++20 -O2 -pthread -I"$work/arm-gxm-720/profile/source/ps2xRuntime/include" src/test_worker720.cpp -o "$work/worker720-test"
"$work/worker720-test"
```

## Local ARM build · 从自备原盘构建

Complete steps 1–4 of the [private input guide](docs/clean_guest.md) in one Bash session. `helpers` points to this repository's `tools/` directory, while `tools` points to the separate upstream PS2Recomp checkout. Use a local Linux or WSL filesystem. Set `VITASDK`, `SSE2NEON` and `VITA_MODULES` before running the two commands below. `UFE_VITA2D_ARCHIVE` overrides the SDK's libvita2d archive. The first command checks configuration. The second builds and validates a private package without installing it.

Tested dependencies include ARM GCC 15.2.0, CMake 3.28.3, Ninja 1.11.1, sse2neon v1.9.1, raylib-vita 5.5 and SDL2 with PVR support. The required module filenames appear in step 4 below.

1. 按 [原盘与 Linux runner 准备说明](docs/clean_guest.md) 的第 1 至 4 节执行，保留同一 Bash 会话中的 `helpers`、`work`、`game` 变量。脚本检查 74 个原盘输入、59 个 ERX、EE 和 ERX 的暂存结果，以及三份 VU1 输入。交互采集得到的文件也可使用，需将下面的 `--capture` 改为对应目录。
2. 在 Linux 或 WSL 的本地文件系统准备 VitaSDK、raylib-vita 5.5、带 PVR 支持的 SDL2 和相应的 SDK 导入库。实测环境使用 ARM GCC 15.2.0、CMake 3.28.3、Ninja 1.11.1 和 sse2neon v1.9.1。`VITASDK` 指向包含 `bin` 和 `share` 的 SDK 根目录，`SSE2NEON` 指向包含 `sse2neon.h` 的本地目录。ARM 端的 CMake 配置禁用依赖下载。
3. 准备本地 [libvita2d](https://github.com/xerpi/libvita2d) 静态库。设置环境变量 $UFE_VITA2D_ARCHIVE，指向含 color_v、color_f、texture_v 和 texture_tint_f 着色器的 libvita2d.a。若位于 VitaSDK 默认库目录，变量可以省略。脚本在本地提取并检查程序格式和参数，保留 [MIT 声明](libvita2d-license.txt)。源码仓库不提供编译后的着色器。
4. 将 `VITA_MODULES` 指向自己提供的模块目录。需要 `libGL.suprx`、`libGLESv2.suprx`、`libIMGEGL.suprx`、`libgpu_es4_ext.suprx`、`libpvrPSP2_WSEGL.suprx`。这些文件不包含在本源码中。
5. 先核对配置，再执行完整构建。两个超大函数单独以 ARM 模式串行编译。建议首次运行保留 `--jobs 1`，相同命令支持重用已完成的 Ninja 对象。

```bash
python3 -B "$helpers/build_gxm.py" --root "$game" --work "$work/arm-gxm-720" \
  --sdk "$VITASDK" --sse2neon "$SSE2NEON" --configure-only

python3 -B "$helpers/build_gxm.py" --root "$game" --work "$work/arm-gxm-720" \
  --sdk "$VITASDK" --sse2neon "$SSE2NEON" \
  --capture "$work/capture/vu1_capture" --modules "$VITA_MODULES" --jobs 1
```

编译前会校验自备的 `SLPS_254.41`，并在本地读取登场回调检查所需的 7 个比对值。输入或片段校验失败时会停止构建。

先生成 01.18 基线，再按 02.20 的编译方式把 12 个对象替换到两个静态库。其余翻译单元继续使用基线头文件。VU1 构建依次应用 FIFO、事件延迟结算、FMAC 合并和标量浮点优化。链接器检查手柄、线程、显示和 VU1 入口，拒绝带有限速器或固定日历的可执行文件。重新预链接 ERX 后须与原始本地输出逐文件一致。

最终输出在 `$work/arm-gxm-720/device/ps2EntryRunner-r6-startup96-direct-battle720.vpk`。脚本核对 66 个归档成员，包括 1 个 SELF、1 个 SFO、5 个本地模块和 59 个 ERX。此包包含用户本地生成的内容，只在私有工作区保存。工具不会自动上传、安装或启动。

## Device behavior · 真机行为

The application ID is `UFDR00001`. Installing a new private build uses the same application slot. The scripted route aims to hand control to the player once both the game clock and pad reads reach 1800, then stop at 1860. A failed entrance guard or a prolonged stall can end a run earlier. Hold L, R, START and SELECT together for about two seconds to request a stop.

- 标题 ID 为 `UFDR00001`，安装时会使用同一测试应用的位置。将自备 `disc/` 的内容按原目录结构放在 `ux0:data/UFEV00001/game/`，默认入口为 `SLPS_254.41`。
- 系统向 ARM 游戏工作线程申请 1 MiB 栈。能查询实际大小时，若低于请求值，工作线程会记录短栈并结束。无法取得大小时会留下单独的诊断标记。
- 程序尝试自动进入对战，游戏时钟和手柄读取进度均到 1800 后交给手柄，均到 1860 后停止。控制区间只有约 60 个游戏步。实际时长取决于运行速度。最长运行 3200 秒，按住 L、R、START、SELECT 四键约 2 秒可请求退出。
- 输入进度在第 1330 至 1859 步时，若连续 60 秒没有推进，程序会请求退出。单次超过 5 秒的采样间隔不计入停滞时间。遇到未通过检查的空回调也会请求退出。真机测试中出现过登场末尾提前退出。
- 本地诊断位于 `ux0:data/UFDR00001/`，其中包括 `boot.log`、`frames.tsv`、`display.tsv`、`gxm-stats.tsv`、`device-load718.tsv`、`progress719.txt` 和沿用基线命名的 `r618-xx` 标记目录。调试时保留自己的原始记录，仅分享清理过的汇总数据。

## Verification scope · 验证范围

The local reproduction reused baseline ARM and VU1 objects. After normalizing one embedded diagnostic source path, all 12 rebuilt objects, the final ELF and all 66 package entries matched the private reference. A fresh build on a second machine remains unverified. See the [measurements](docs/BENCHMARKS.md) for the separate hardware and emulator results.

各层源码使用版本清单核对。基线的 ARM 构建曾逐项比对 6,314 条编译作业。在独立目录重放 02.20 源码时，复用了基线 ARM 对象和本地生成的 VU1 对象，重新编译了 12 个变更对象。其中 IPU 的诊断宏记录了源文件路径。只对齐这个路径后，12 个对象、最终 ELF 和 VPK 内全部 66 项的内容均与私有真机构建逐字节一致。中间 GPU 静态库和 VPK 容器的整体摘要仍有差异。另带 LiveArea 图标的私有包多出 4 个界面文件，以上 66 项内容相同。公开脚本尚未在另一台空白机器上从头验证。运行数据和已知问题见 [README](README.md)。来源与许可见 [NOTICE.md](NOTICE.md) 和 [LICENSE](LICENSE)。
