# Prepare private runner and VU1 inputs · 自备原盘与本地构建

Start at the **lab repository root** in a Linux Bash session. Use Python 3.10+, Git, Clang, lld, CMake 3.21+, Ninja and raylib build dependencies on an x86-64-v3 host. All generated files belong in a separate private workspace. Keep the same shell for the [ARM build](../BUILD.md).

1. Check out both pinned revisions. `helpers` is the lab's `tools/` directory. `tools` is the upstream PS2Recomp checkout. Stop after the second checkout for the source-only replay in the build guide.
2. Place your own Japanese release files under `$game/disc/` with original names and directory structure. Prelink once. For existing output use the read-only checks instead.
3. Build the Linux runner in a fresh checkout. The upstream rebuild script replaces generated files. Keep `vu1aot/images/` free of binary captures at this stage.
4. Build the private headless runner and capture inputs to a new directory. Validate the three selected VU1 images before returning to [BUILD.md](../BUILD.md). Interactive capture is optional.

本文覆盖 01.18 基线和后续 3D 对战分支共用的前置步骤。每个构建者在自己的 Linux 或 WSL 工作区生成游戏相关文件。完成后有一份本地 runner 源码树、59 个预链接 ERX 模块和可复核的 VU1 输入。掌机端运行时、ARM 编译及 VPK 打包另行处理。

## 1. 准备独立的 Linux 工作区

使用支持 x86-64-v3 的 Linux 主机、Python 3.10 或更高版本、Git、Bash、Clang 与 lld、CMake 3.21 或更高版本、Ninja 和 raylib 的 Linux 编译依赖。建议在 Linux 本地文件系统操作。首次 CMake 配置会获取依赖，可使用已有的 FetchContent 缓存。相关上游 CMake 指定了 raylib 5.5、ELFIO Release_3.12、toml11 v4.4.0、fmt 12.1.0、libdwarf v2.2.0、rabbitizer 1.14.3、nlohmann_json v3.11.3。

从本项目仓库根目录开始，在同一个 Bash 会话中依次执行。工作目录应为空，单独保留自备原盘和存档。上游 `rebuild.sh` 会删除并重建 `work/output`、`erx/step2/gen` 及 runner 内若干文件。

```bash
set -euo pipefail
umask 077
helpers="$(pwd -P)/tools"
work=$(mktemp -d "$HOME/ufe3-private.XXXXXXXX")
game="$work/ufe3-recomp"
tools="$game/tools/PS2Recomp"
printf 'Private workspace %s\n' "$work"
unset VITASDK CMAKE_TOOLCHAIN_FILE PS2X_TOOLS PS2X_RECOMP
git -c core.autocrlf=false clone --no-checkout https://github.com/idiazraz/ufe3-recomp.git "$game"
git -C "$game" -c core.autocrlf=false checkout --detach 88d0e29cf0272bffe5d0e849a9c6937e44d40c68
git -c core.autocrlf=false clone --no-checkout https://github.com/ran-j/PS2Recomp.git "$tools"
git -C "$tools" -c core.autocrlf=false checkout --detach c5a9d02573410a2085a4b4b831b0b68ba3515440
python3 -B "$helpers/clean_guest.py" source --root "$game" --require-git
git -C "$tools" apply --check "$game/patches/ps2recomp.patch"
git -C "$tools" apply "$game/patches/ps2recomp.patch"
python3 -B "$helpers/clean_guest_host.py" --tools "$tools" --check
```

已有两份干净、固定提交的上游源码时，可直接设置 `work`、`game`、`tools`、`helpers` 并跳过克隆。`source` 对 11 份关键文本按 LF 归一化校验，`--require-git` 另查两个 HEAD。它不会校验每个依赖的工作树状态。上游 `setup.sh` 遇到补丁不匹配时可能继续执行，上面的显式检查会立即报错。已经应用过补丁时，用 `git -C "$tools" apply --reverse --check "$game/patches/ps2recomp.patch"` 只读确认。

## 2. 检查原盘并生成 ERX

把自己从日版 `SLPS-25441` 原盘得到的文件放在 `$game/disc/`，保持目录结构、文件名、大小写。检查器只接受已知版本的 74 个必要文件，包括 `SLPS_254.41`、`SYSTEM.CNF`、`SOUNDMAN.IRX`、`IOPRP300.IMG`、`FILE1.BIN` 至 `FILE4.BIN`、`IRX/` 以及 `ERX/{PLAYER00,PLAYER20,MISN}/`。无需将 ISO 交给脚本。

```bash
python3 -B "$helpers/clean_guest.py" prelink --root "$game"
```

`prelink` 会先核对主程序及 74 个文件的聚合 SHA-256，再调用上游 `erx/erx_prelink.py`。上游可能带有 `erx/out/manifest.json`，而 `rebuild.sh` 只按该文件是否存在决定是否补做预链接，所以应先走此步。检查器仅在 `erx/out` 不存在、为空或只有上游清单时接受生成。完成后核对 59 个模块的名称、路径、大小、地址对齐、区域边界、上游修复检查结果和 `MISN_7.bin` 的 0x11e0 字节大小。

已有本地输出时可用以下两个只读命令。`erx` 核对布局和清单中的状态，最终打包前仍需把重新生成的 59 个文件与本地输入逐字节比较。

```bash
python3 -B "$helpers/clean_guest.py" check --root "$game"
python3 -B "$helpers/clean_guest.py" erx --root "$game"
```

## 3. 生成 Linux runner

保持 `$game/vu1aot/images/` 中没有 `*.bin`。下游 ARM 独立编译 VU1，提前放入镜像会让上游重复生成 `ufe3_vu1_aot.cpp`。以下示例关闭调试界面、FFmpeg 和详细日志。关闭 FFmpeg 会影响影片显示，这条路线只验证构建输入。

```bash
cmake -S "$tools" -B "$tools/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_CXX_FLAGS=-march=x86-64-v3 -DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=lld \
  -DCMAKE_EXPORT_COMPILE_COMMANDS=ON -DPS2X_ENABLE_SCCACHE=OFF \
  -DPS2X_BUILD_STUDIO=OFF -DPS2X_BUILD_TEST=OFF -DPS2X_ENABLE_DEBUG_UI=OFF \
  -DPS2X_ENABLE_FFMPEG=OFF -DPS2X_ENABLE_AGRESSIVE_LOGS=OFF \
  -DPS2X_ENABLE_RUNTIME_LOGS=OFF -DPS2X_ENABLE_IOP_RPC_TRACE=OFF
cmake --build "$tools/build" --target ps2_recomp ps2_analyzer -j2
cpus=$(python3 -c 'import os; print(",".join(map(str, sorted(os.sched_getaffinity(0))[:2])))')
taskset -c "$cpus" bash "$game/rebuild.sh"
python3 -B "$helpers/clean_guest.py" runner --root "$game" --host-build "$tools/build"
```

`rebuild.sh` 最后的生成目标为 `ps2EntryRunner`，并发度用 `nproc`。示例通过 Linux 的 `taskset` 仅给这条命令分配最多两个允许的逻辑核心，降低大批量编译时的内存压力。编译中断且生成阶段已完成时可单独执行 `cmake --build "$tools/build" --target ps2EntryRunner -j1`，再执行 `runner` 检查。

| 阶段 | 本地输入和输出 |
| --- | --- |
| EE | `work/ufe3.toml` 驱动 `ps2_recomp`，生成 `work/output/*.cpp` 和头文件。应用专属覆盖代码来自 `game/*.cpp` |
| ERX | `erx_wrap.py` 为每个模块产生包装 ELF 和配置，逐个运行重编译器。`erx_post.py` 合并注册和头文件，`erx_bindings.py` 与 `erx_tables.py` 生成绑定及元数据表 |
| runner | `ps2xRuntime/src/runner/` 接收 EE 与覆盖实现、`erx/` 和 `erx_tables.cpp`。公共生成头进入 `ps2xRuntime/include/` |
| 核对 | `runner` 比较输入和暂存的每份 C++ 源码及头文件，拒绝额外编译单元，打印本地聚合 SHA-256。`--host-build` 同时检查编译数据库和 x86-64 ELF 类型 |

## 4. 无窗口采集与验证

[clean_guest_host.py](../tools/clean_guest_host.py) 读取本地 Ninja 链接命令和编译数据库，只在新的私有目录内生成两份修改过的原生实现和独立可执行文件。默认重编 `ps2_runtime.cpp` 与 `Kernel/EeScheduler.cpp`。上游补丁已有 `PS2X_PAD_SCRIPT` 与 `PS2X_VU1_DUMP_DIR`，其自带 `run_headless.sh` 使用 KWin 和 Xwayland。这里直接省去窗口和音频初始化，在同一线程驱动调度器，固定日历并为每个 VBlank 输出场景编号。仅使用自己构建并信任的编译数据库和可执行文件。

```bash
python3 -B "$helpers/clean_guest_host.py" --tools "$tools" --out "$work/headless"
python3 -B "$helpers/clean_guest_capture.py" --root "$game" \
  --runner "$work/headless/runner" --output "$work/capture"
python3 -B "$helpers/clean_guest.py" vu1 --capture "$work/capture/vu1_capture"
```

采集目录必须是源码树之外的新目录。采集器在临时会话中链接自备原盘文件，使用空白记忆卡目录，保存私有日志 `private-run.log` 和 `vu1_capture/`。默认超时 900 秒，可传 `--timeout` 调整。验证项包括连续 1 至 1880 的游戏时钟、`PL_00` 与 `PL_24` 启动记录、1668 至 1795 共 128 个时钟处于场景 7，以及三个选定的 16384 字节 VU1 镜像的 SHA-256。任何失败均应保留失败日志并为下一次尝试指定新目录。多出的镜像不自动加入 ARM 构建。通过这些检查仅说明该路线采集输入符合预期，不能证明图像正确或达到掌机目标帧率。

若上游原生运行时在固定路线停滞，`clean_guest_host.py` 可重复传 `--overlay` 叠加已准备的原生源码根目录，最后一层优先，各层含 `ps2xRuntime/src/lib` 或 `ps2xIOP/src`。仅对预先选定的兼容原生翻译单元重编。不要混用不同 ABI 或与头文件布局不一致的对象。也可手动在图形 Linux 环境中运行下列命令，进入对战再退出。交互方式只核对捕获的三个输入，不验证脚本路线。

```bash
python3 -B "$helpers/clean_guest_capture.py" --root "$game" \
  --runner "$tools/build/ps2xRuntime/ps2EntryRunner" \
  --output "$work/interactive" --interactive
```

## 5. ARM build · 交给 ARM 构建

After step 4 return to the [02.25 build guide](../BUILD.md). Keep the same private workspace. The example below validates the compiled VU1 objects after the ARM build.

完成前四节后，返回 [02.25 构建说明](../BUILD.md) 的 ARM 步骤。01.18 基线和 02.25 对战包使用同一应用 ID `UFDR00001`，以 `ux0:data/UFEV00001/game/SLPS_254.41` 为默认启动路径。[native_gxm.py](../tools/native_gxm.py) 已包含重建 01.18 原生层的流程，无需作者原有的临时目录或旧测试包。

- 掌机端使用 VitaSDK、sse2neon v1.9.1、raylib-vita、SDL2/PVR 等本地依赖。原生目标使用 Cortex-A9，Unity 批量为 4。`sub_0033ADF8_0x33adf8.cpp` 与 `sub_00343990_0x343990.cpp` 分开以 `-marm -O1 --param=ggc-min-expand=20` 编译，并跳过 Thumb 预编译头。
- 打包需要本地提供 `libgpu_es4_ext.suprx`、`libIMGEGL.suprx`、`libGLESv2.suprx`、`libpvrPSP2_WSEGL.suprx` 和 `libGL.suprx`。这五个模块以及预链接 ERX 只供本地打包使用。
- 当前版本依次采用 FIFO、延迟事件、FMAC 合并、标量辅助函数优化。只为选定的三张镜像运行上游 `vu1aot/vu1aot.py`，每份生成报告都要求 `unsupported pairs 0`。ARM 生成器保留原始输入摘要，逐个编译后以 `arm-vita-eabi-g++ -r` 合并成 `compiled.o`。包含 `manifest.json` 后可用以下命令再次校验。对象检查仅确认 ELF 类型、输入摘要和本地清单中的对象摘要。

```bash
python3 -B "$helpers/clean_guest.py" vu1 --capture "$work/capture/vu1_capture" \
  --compiled "$work/arm-gxm-v2/vu1-arm-scalar"
```

## 6. 公开仓库边界

公开仓库应按清单只纳入手写的构建脚本、文档、已审阅的真机照片、匿名测量数据、测试和可再分发的原生改动。私有工作目录必须放在公开仓库之外。除原盘和 `disc/` 外，还须排除以下内容。

- `work/output/`、`erx/out/`、`erx/step2/{cfg,wrap,gen,out}/`、`erx/step3/out/`、`ps2xRuntime/src/runner/`、生成头文件、注册表、绑定表、导出名和反汇编。
- `vu1aot/images/`、`vu1aot/out/`、`vu1_capture/`、由微程序生成的 C++、各类对象、库、构建缓存、响应文件、ELF、VPK、`eboot.bin`、`*.suprx`。
- 截图、日志、转储、存档、设备密钥、固件、含个人机器路径的配置和调试信息。不要把本地生成的差异补丁自动视为可发布文件。
