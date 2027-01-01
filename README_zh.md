# UFE3 Vita Lab · 奥特曼格斗进化 3 × PS Vita

[English](README.md) | [中文](README_zh.md)

**实验分支 · GXM v2（02.25）**。02.24 真机在登场时提前退出。02.25 在[限速 Vita3K 测试](docs/BENCHMARKS.md)中跑完了 128 步脚本对战。无计时版两轮中一轮遇到 EE 入口缺失。真机尚未验证。请查看[构建和采集步骤](BUILD.md#compare-on-hardware)。下文介绍早期基线。

这是把 PS2 日版《奥特曼格斗进化 3》（奥斗 3，`SLPS-25441`）移植到 PS Vita 的实验项目。

项目基于 [PS2Recomp](https://github.com/ran-j/PS2Recomp) 和 [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) 静态重编译，使用掌机原生 `sceGxm` 接口绘制 3D 场景。

## PS Vita 真机实拍

| 标题画面 | 角色选择 | 带贴图的 3D 登场 |
| :---: | :---: | :---: |
| [![PS Vita 真机标题画面](docs/images/vita-title.jpg)](docs/images/vita-title.jpg) | [![PS Vita 真机选人界面](docs/images/vita-select.jpg)](docs/images/vita-select.jpg) | [![PS Vita 真机怪兽登场](docs/images/vita-entrance.jpg)](docs/images/vita-entrance.jpg) |

三张照片均取自宣传片中的掌机实拍，点击可查看大图。预告片里的交手镜头来自限速 Vita3K。

## 当前进度

| 平台 | 已经看到的画面 | 当前进展 |
|---|---|---|
| PS Vita 真机 | 标题、主菜单、选人、带贴图的 3D 登场 | 02.20 登场尾段约 **2.17 帧/秒**，本轮在正式交手前提前退出。02.23 调试版已安装，等待真机复测 |
| 限速 Vita3K | 选人、开战、攻击与受击 | 02.23 复测完成 128 个对战步，约 **0.97 帧/秒**，测试脚本已跑完 |

02.20 在首次有效 3D 绘制之前有约 5 秒达到了 **16.43 次更新/秒**。进入 3D 登场后，尾段降到 **2.17 次更新/秒**。两段都早于正式交手。目标是在正常游戏速度下每秒显示 30 张新画面。**真机完整对战尚未验证。**

[02.20 源码与测试工具](https://github.com/Senny0v0/ufe3-vita-lab/releases/tag/r720-preview.1) · [实测记录](PROGRESS.md) · [性能对照与测量口径](docs/BENCHMARKS.md) · [本地构建](BUILD.md)

## 公开构建基线 · 02.20

- [线程与登场补丁](patches/handoff-720.patch)将图形命令和完成通知分开，唤醒后重新确认工作进度。新增登场时的回调检查、停滞检测和合并写入的诊断记录。与 [02.14](https://github.com/Senny0v0/ufe3-vita-lab/releases/tag/r714-preview.1) 相比，模型、贴图、着色器和渲染分辨率保持不变。

- [渲染器](src/ufe_gpu.c)使用 PSV 的 GXM 绘制符合条件的带贴图和深度的三角形。启动时验证清屏、深度、纹理和第二次读回，绘制失败会停止并记录。CPU 负责执行静态重编译的 EE 代码、VU1 标量浮点计算、图形命令整理、部分特效和界面。
- [原生接入补丁](patches/native-gxm.patch)把同一场景中符合条件的绘制放进同一个深度缓冲，避免后绘制的背景盖掉角色。当前仍有背景缺口、光照、雾、透明边缘和纹理透视问题。几何变换和颜色回读仍需优化。
- 测试脚本会尝试自动选人和开打。限速模拟器能走到手动输入阶段，约 60 个游戏步后自动退出。当前版本供开发测试，尚不适合正常游玩。

真机有一轮停在白色过场。另一轮通过过场，在登场末尾遇到空回调，程序保护性退出。02.23 仍是本地调试版，等待真机复测。

## 在电脑上复算

在仓库根目录使用 Python 3.10 或更新版本运行以下四条命令。离线检查只用标准库，无需游戏文件、SDK 或掌机。

```sh
python -B tools/test_gxm.py
python -B tools/test_analyze.py
python -B tools/intro_timing.py
python -B tools/analyze.py
```

前两项应显示 `OK`。第三项应得到登场尾段 60 次更新、耗时 27.677652 秒。第四项应得到 698 版中位数 0.962 帧/秒。

从当前源码构建需要[自备日版原盘及依赖](docs/clean_guest.md)。已发布的 02.20 ZIP 仍使用旧目录，解压该版本后请按包内说明操作。

## 参与协作

- **登场后退出**。结合手柄读取次数、最后一次有效绘制和 `intro-null-call` 判断，区分空回调保护和停滞检测。
- **GXM 读回**。分别测量提交、等待和颜色复制的耗时，验证画面一致且缓冲没有被提前复用。
- **ARM / NEON**。用自制输入对照 [VU1 标量实现](tools/vu_scalar_fast.py)，检查正负零、非正规数、溢出和各通道标志。

如果你也在做这个移植，欢迎[发一个 Issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new)聊聊平台、进度和遇到的问题。也欢迎交流 ARM 上的 VU1 计算、GXM 渲染和真机复测。请只提交自己有权分享的技术资料，别上传游戏文件、生成代码、密钥或原始设备日志。详见[协作说明](CONTRIBUTING.md)。

## 致谢与声明

感谢 [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp)、[PS2Recomp](https://github.com/ran-j/PS2Recomp) 和 [libvita2d](https://github.com/xerpi/libvita2d) 的开发者。详见[源码说明](NOTICE.md)、[许可证](LICENSE)和 [libvita2d 许可](libvita2d-license.txt)。

本项目由爱好者独立开发，与索尼、游戏权利方和上游维护者没有官方关联。仓库不含游戏资源、生成的游戏代码、掌机模块、密钥或安装包。

*开发过程中使用了 AI 辅助工具。公开的 02.20 运行时已在 Vita3K 和 PS Vita 真机上测试。*
