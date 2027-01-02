# Build the experimental native GXM v2 runtime · 真机构建

Start in the **repository root**. For the offline checks, use [Quick start](README.md#quick-start). To replay the patches, use the two pinned checkouts below. A full build also requires your own Japanese release, locally captured VU1 inputs, VitaSDK, libvita2d and five local runtime modules. Keep all generated files outside this repository.

The default build on `main` is **02.25** with native GXM v2 and stage timers disabled. Use `--profile-stages` to reproduce the [hardware measurement](docs/BENCHMARKS.md#ps-vita-hardware-0225). Only `--reference` enables the synchronous comparison renderer and its startup readback probe.

主分支默认使用 GXM 绘制、合成和缩放。真机 128 步对战记录来自计时版。对照版保留原有读回和 CPU 合成，用于同机比较。

## Check the source layers · 源码验证

Run the four offline checks from the repository root with Python 3.10 or newer. No game files or Vita toolchain are required.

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
python3 -B tools/native_gxm.py --root "$game" --work "$work/arm-gxm-v2"
```

`$work` 为私有工作区，`$game` 和 `$work/arm-gxm-v2` 应为分开的目录。首次使用新目录，之后可重用同一个已校验目录。不要把这些目录放进公开仓库。

### Patch order and working directories

[tools/native_gxm.py](tools/native_gxm.py) invokes `git apply --check` before each application. Each patch path starts at the **PS2Recomp source root**, with `ps2xRuntime/` and `ps2xIOP/` as siblings. Keep the paths inside the diffs unchanged.

1. The tool extracts pinned native sources to a temporary `native/` tree. It applies the selected parts of the upstream `$game/patches/ps2recomp.patch` there, then [vita-runtime.patch](patches/vita-runtime.patch).
2. It copies the selected files into a separate temporary `profile/` tree with the same relative paths. There it applies [battle-710.patch](patches/battle-710.patch), [native-gxm.patch](patches/native-gxm.patch), [handoff-720.patch](patches/handoff-720.patch) and [native-gxm-v2.patch](patches/native-gxm-v2.patch), in that order.
3. Once the fingerprints match [tools/native.json](tools/native.json), the two trees become `$work/arm-gxm-v2/native` and `$work/arm-gxm-v2/profile/source`. Do not apply the patches again in these directories or in the lab checkout.

| 文件 | 检查内容 |
| --- | --- |
| [native_gxm.py](tools/native_gxm.py) | 从固定 Git 对象只读取白名单内的原生源码，再应用上游项目补丁的对应部分。工具仓库中已有的二进制模块不参与源码回放 |
| [vita-runtime.patch](patches/vita-runtime.patch) | 26 处文件改动，将上游运行时变为 01.18 的 ARM 基线。包括 CMake、启动、内存、调度、手柄和软件绘图 |
| [battle-710.patch](patches/battle-710.patch) | 12 个 C++ 文件和 5 个头文件，包含对战输入、工作线程、绘图、IPU 和 VU1 运行时优化 |
| [native-gxm.patch](patches/native-gxm.patch) | 在 710 中间层上加入 02.14 的 GXM 对战绘制、渲染校验和按键进度保护 |
| [handoff-720.patch](patches/handoff-720.patch) | 在 02.14 层上改动 5 个文件，更新线程唤醒、回调检查、停滞检测和诊断记录。这一层共 12 个 C++ 文件和 9 个头文件或包含文件 |
| [native-gxm-v2.patch](patches/native-gxm-v2.patch) | 在 02.20 后加入三缓冲提交、按帧配对、分段计时和对照模式。02.25 加入显示缓冲复用和独立的堆配置，覆盖层共 13 个 C++ 文件和 9 个头文件或包含文件。 |
| [ufe_gpu.c](src/ufe_gpu.c) 和 [build_gpu.py](tools/build_gpu.py) | GXM 离屏绘制及本地着色器构建。对照版运行前验证清屏、深度和纹理 |
| [native.json](tools/native.json) | 每个目标的补丁前后 SHA-256 和各层目录摘要。新增文件的原摘要为 `null`。文本使用 LF，旧头文件末尾多余的孤立回车已忽略 |
| [display.cpp](src/display.cpp) 和 [manual_keys.h](src/manual_keys.h) | 直接显示、手柄采样及按键短按保留。省去实验室限速、预览和录像分支 |
| [build_gxm.py](tools/build_gxm.py) 和 [link_gxm.py](tools/link_gxm.py) | ARM 构建、替换原生对象、VU1 生成和链接、本地打包及归档校验 |

### Test the worker without a device

After replay, use a host C++20 compiler to test FIFO ordering, mailbox completion, stage clocks, the stream fast paths and the entrance callback. The entrance test extracts only the decision function and its types from the patched runtime and supplies synthetic instruction words. The [test](src/test_worker720.cpp) supplies its own semaphore implementation and needs no game files or SDK.

如需独立验证线程交接，在本目录重放补丁后使用支持 C++20 的主机编译器运行合成测试。它会模拟信号丢失、合并、超时与事件不可用，检查队列顺序、同步屏障和返回值。测试不需要掌机。

```bash
g++ -std=c++20 -O2 -pthread -I"$work/arm-gxm-v2/profile/source/ps2xRuntime/include" src/test_worker720.cpp -o "$work/worker720-test"
"$work/worker720-test"
g++ -std=c++20 -O2 -pthread src/test_stages.cpp -o "$work/test-stages"
"$work/test-stages"
g++ -std=c++20 -O2 src/test_stream.cpp -o "$work/test-stream"
"$work/test-stream"
sed '1,/^namespace intro719 {/d' "$work/arm-gxm-v2/profile/source/ps2xRuntime/src/lib/ps2_runtime.cpp" | sed '/^struct Watch {/,$d' > "$work/intro_guard.inc"
g++ -std=c++20 -O2 -I"$work" src/test_intro.cpp -o "$work/test-intro"
"$work/test-intro"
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
python3 -B "$helpers/build_gxm.py" --root "$game" --work "$work/arm-gxm-v2" \
  --sdk "$VITASDK" --sse2neon "$SSE2NEON" --configure-only

python3 -B "$helpers/build_gxm.py" --root "$game" --work "$work/arm-gxm-v2" \
  --sdk "$VITASDK" --sse2neon "$SSE2NEON" \
  --capture "$work/capture/vu1_capture" --modules "$VITA_MODULES" --jobs 1
```

编译前会校验自备的 `SLPS_254.41`，并在本地读取登场回调检查所需的 10 个比对值。输入或片段校验失败时会停止构建。

先生成 01.18 基线，再按 02.20 的编译方式把 12 个对象替换到两个静态库，再用第 13 个对象替换直接链接的堆配置。其余翻译单元继续使用基线头文件。VU1 构建依次应用 FIFO、事件延迟结算、FMAC 合并和标量浮点优化。链接器检查手柄、线程、显示和 VU1 入口，拒绝带有限速器或固定日历的可执行文件。重新预链接 ERX 后须与原始本地输出逐文件一致。

### Startup clocks in 02.25 · 启动频率

Both profile and fast request ARM 444, bus 222, GPU 222 and GPU XBAR 166 MHz once per process before EE memory and graphics initialization. The existing Vita link includes `ScePower_stub`. Look for the latest `[power]` line in `ux0:data/UFDR00001/boot.log` immediately before `[init] 1 memory begin`. Each domain records its request (`_req`), setter return code (`_rc`) and signed getter result after all four requests (`_mhz`). Negative results indicate errors. Startup continues even if a request fails.

PSVshellPlus can override the requests with a per-title lock. The app never requests 500 MHz or reapplies settings each frame. Compare the app readings with the in-game panel on hardware. Vita3K only verifies the software path.

两个版本都只在进程启动时请求一次频率。查看 `boot.log` 最新的 `[power]` 行，按 CPU、总线、GPU、XBAR 顺序核对请求值、返回码和应用读数。500 MHz 由 PSVshellPlus 控制，请结合真机面板判断锁频效果。

On the measured Vita, `boot.log` failed to open. If a run contains a `power-log-failed` marker, use the `arm_mhz`, `gpu_mhz` and `xbar_mhz` columns of that run’s `device-load718.tsv`. These columns cannot confirm the bus reading or setter return codes.

### Memory and exit checks in 02.25

The newlib heap is 128 MiB. The linker replaces the direct runner object that owns the heap setting. Use a fresh private work directory. The frame cache retains the 640-pixel pitch and allocates only the active rows. A 640 × 224 surface uses 560 KiB. The profile records newlib arena size, live allocation bytes and the allocator’s top chunk in `progress719.txt`. These counters cannot measure total system memory or GPU activity.

For a 60-second stall, the profile writes the last scheduled thread, call depth, return address and up to six branch pairs as `stall-*` markers **after** the worker joins. The last scheduled guest PC can differ from the currently executing callee.

Keep the new run’s `r618-xx` directory and `frames.tsv` together. For a native v2 profile, pass the marker directory or a UTF-8 list of its entry names to the offline check. The check requires a complete fight interval, input handoff, scheduled stop and scheduler return. It rejects caught worker exceptions even if the process exit code was zero.

```bash
python3 -B tools/check_fight.py "$work/markers.txt" "$work/frames.tsv"
# Only for a separate fast build, without a timing file
python3 -B tools/check_fight.py "$work/fast-markers.txt" --fast
```

真机复测时，请把同一轮的标记目录、提交记录和分段计时一起保存。若出现 `ee-throw-*`，先核对异常类型、游戏步、线程位置和堆空间。完整版本号以安装包为准，路线编号沿用 720。只分享汇总结果。

### Compare on hardware

Run from the lab root after preparing the environment and private inputs above. The v2 directory must be separate from existing 02.20 builds. Each option writes a different directory under `device/` and checks all 66 private package members.

```bash
v2="$work/arm-gxm-v2"
args=(--root "$game" --work "$v2" --sdk "$VITASDK" --sse2neon "$SSE2NEON"
      --modules "$VITA_MODULES" --capture "$work/capture/vu1_capture" --jobs 1)
python3 -B tools/build_gxm.py "${args[@]}" --reference
python3 -B tools/build_gxm.py "${args[@]}" --profile-stages
python3 -B tools/build_gxm.py "${args[@]}"
```

| Directory | Defines | Renderer | Stage log |
|---|---|---|---|
| `reference` | `UFE_REFERENCE`, `UFE_PROFILE_STAGES` | Synchronous comparison with CPU merge and scaling | `stages-reference.tsv` |
| `profile` | `UFE_PROFILE_STAGES` | Native v2 | `stages-v2.tsv` |
| `fast` | Neither | Native v2 without stage counters | None |

Both renderers check an empty callback during entrance. The first acceptance requires a verified caller, predecessor, stack and next link. The 02.25 guard allows the same object to recur once per advancing input poll with a fresh matching predecessor. Unrecognized calls still stop the run. The cause of the empty callback remains unknown.

All three packages share title ID `UFDR00001`. Keep your prior installer for rollback. Install only one at a time. Use VitaShell FTP on your local network and set `VITA` to the IP shown by VitaShell. Repeat the following for `mode=reference`, `mode=profile` and finally `mode=fast` if desired.

```bash
mode=reference
curl -fS -T "$v2/device/$mode/ufe3-gxm-v2.vpk" "ftp://${VITA}:1337/ux0:/vpk/ufe3-v2-$mode.vpk"
```

Stop FTP, install the selected VPK and run the same scripted route with the same clock settings. Let the app exit normally to flush the final window. Restart FTP and download the report before the next launch.

```bash
case "$mode" in
  reference) log=stages-reference.tsv ;;
  profile)   log=stages-v2.tsv ;;
  fast)      log= ;;
esac
if [ -n "$log" ]; then
  curl -fS "ftp://${VITA}:1337/ux0:/data/UFDR00001/$log" -o "$work/$log"
  tail -n 12 "$work/$log"
fi
```

After both runs, inspect the two windows containing the same guest tick. Use 1520 for entrance or 1740 for the published combat window. Check the printed ranges before comparing. A window can include ticks with no geometry.

```bash
python3 -B tools/stage_report.py --tick 1740 "$work/stages-v2.tsv"
# For a separate reference comparison, if both runs reached the same interval
python3 -B tools/stage_report.py --tick 1740 "$work/stages-reference.tsv" "$work/stages-v2.tsv"
```

Each report groups 60 distinct presentation ticks, with an additional partial window on clean exit. Each row contains the first and last tick, sample count, skipped ticks, stage, median and nearest-rank P95 in microseconds. Compare like-for-like windows, especially near 3D entrance. Gaps accumulate work across multiple ticks. Repeated polls of the same tick do not create zero samples.

| Stage | Measured work |
|---|---|
| `ee` | EE scheduler, guest execution and IOP cycles, excluding scheduler idle and nested spans |
| `vif_vu` | VIF1 unpack and VU1 execution, including AOT and fallback |
| `gs` | GIF submission, parsing, raster worker batches, projection, texture preparation and CPU frame latch |
| `gxm` | Mailbox latency and command encoding including geometry-slot waits. The reference includes finish and readback |
| `merge` | CPU GS VRAM merge. This code is absent in v2, so zero is expected |
| `display` | CPU layer staging, scaling, compositing commands and presentation submission, including UI-only slot waits |

Nested timers are exclusive on each thread. Stages from different threads can overlap. Display queue callbacks and actual GPU execution are asynchronous. Summing stage medians cannot predict FPS or GPU occupancy. The 30 FPS wall-time budget is 33.33 ms per distinct displayed update. Profile-mode `frames.tsv` counts queued frames and does not prove visible image changes.

### Native presentation path

The GS producer snapshots texture content as it batches. At presentation it swaps the packet under the raster lock. The display thread takes the corresponding packet under the same picture lock as the CPU image. If it falls behind, both layers of an older picture can be skipped together. A single GXM owner accepts submitted CPU data and queues rendering without waiting for the GPU to finish each scene.

Each of three slots owns mapped vertices, indices, decoded texture storage, color, depth, CPU fallback texture and scanout buffer. Fragment notifications retire input storage. Display sync objects protect scanout. The CPU compares 16-row bands in cached RAM and accumulates damage separately per slot. The display pass draws the fallback layer and then the textured 3D surface over it. CPU HUD elements can be occluded. Effects reading GS VRAM cannot see the GPU layer. The former 560 KiB readback is absent. A completely changed 640 × 224 CPU layer can still require a 560 KiB upload.

## Device behavior · 真机行为

The application ID is `UFDR00001`. Installing a new private build uses the same application slot. The scripted route aims to hand control to the player once both the game clock and pad reads reach 1800, then stop at 1860. A failed entrance guard or a prolonged stall can end a run earlier. Hold L, R, START and SELECT together for about two seconds to request a stop.

- 标题 ID 为 `UFDR00001`，安装时会使用同一测试应用的位置。将自备 `disc/` 的内容按原目录结构放在 `ux0:data/UFEV00001/game/`，默认入口为 `SLPS_254.41`。
- 系统向 ARM 游戏工作线程申请 1 MiB 栈。能查询实际大小时，若低于请求值，工作线程会记录短栈并结束。无法取得大小时会留下单独的诊断标记。
- 程序尝试自动进入对战，游戏时钟和手柄读取进度均到 1800 后交给手柄，均到 1860 后停止。控制区间只有约 60 个游戏步。实际时长取决于运行速度。最长运行 3200 秒，按住 L、R、START、SELECT 四键约 2 秒可请求退出。
- 输入进度在第 1330 至 1859 步时，若连续 60 秒没有推进，程序会请求退出。单次超过 5 秒的采样间隔不计入停滞时间。遇到未通过检查的空回调也会请求退出。真机测试中出现过登场末尾提前退出。
- 各模式的诊断文件有所不同。对照版的本地诊断位于 `ux0:data/UFDR00001/`，其中包括 `boot.log`、`frames.tsv`、`display.tsv`、`gxm-stats.tsv`、`device-load718.tsv`、`progress719.txt` 和沿用基线命名的 `r618-xx` 标记目录。调试时保留自己的原始记录，仅分享清理过的汇总数据。

## Verification scope · 验证范围

The historical 02.20 reproduction reused baseline ARM and VU1 objects. After normalizing one embedded diagnostic source path, all 12 rebuilt objects, the final ELF and all 66 package entries matched the private reference. A fresh build on a second machine remains unverified. See the [measurements](docs/BENCHMARKS.md) for the separate hardware and emulator results.

以下为历史 02.20 复现记录。各层源码使用版本清单核对。基线的 ARM 构建曾逐项比对 6,314 条编译作业。在独立目录重放 02.20 源码时，复用了基线 ARM 对象和本地生成的 VU1 对象，重新编译了 12 个变更对象。其中 IPU 的诊断宏记录了源文件路径。只对齐这个路径后，12 个对象、最终 ELF 和 VPK 内全部 66 项的内容均与私有真机构建逐字节一致。中间 GPU 静态库和 VPK 容器的整体摘要仍有差异。另带 LiveArea 图标的私有包多出 4 个界面文件，以上 66 项内容相同。公开脚本尚未在另一台空白机器上从头验证。运行数据和已知问题见 [README](README.md)。来源与许可见 [NOTICE.md](NOTICE.md) 和 [LICENSE](LICENSE)。
