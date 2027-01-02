# UFE3 Vita Lab · 奥特曼格斗进化 3 × PS Vita

[English](README.md) | [中文](README_zh.md)

**PS Vita 真机已经跑完 128 步脚本 3D 对战。** 目前每秒只能推进约一步。目标是在正常游戏速度下每秒显示 30 张不同画面。

这是 PS2 日版《奥特曼格斗进化 3》（`SLPS-25441`）的实验性移植。项目使用 [PS2Recomp](https://github.com/ran-j/PS2Recomp) 和 [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp) 静态重编译，以原生 `sceGxm` 绘制、合成并显示 3D 画面。

## 02.26 真机性能热点

深度计时实验版在真机上完成 **128/128 步对战，用时 117.227 秒，平均 1.092 步/秒**。主分支 `main` 的可构建版本仍是 02.25。[详细测量与优化建议](docs/BENCHMARKS.md#0226-real-hardware-deep-profile)

| 优化目标 | 真机测量结果 |
| --- | --- |
| VU1 `0x00002C80` · `936c3474` | 占已归因 VU1 耗时的 **96.08%**，平均每步 190.58 ms |
| GS 贴图与调色板 | 解码图像缓存命中率达 99.77%，准备耗时中位数仍为 **168.56 ms** |
| CPU 回退绘制 | 处理了 10.81% 的三角形，单步耗时 P95 达 **713.93 ms** |
| EE 与 PATH1 | 前三个入口占 EE 自身耗时的 **39.91%**，锁与队列等待 P95 为 196.20 ms |

## 02.25 公开版本

| PS Vita 真机 · 02.25 计时版 | 验证结果 |
| --- | --- |
| 脚本 3D 对战 | **128 步用时 129.48 秒，平均 0.989 步/秒**。第 1805 步交还手柄，第 1865 步正常退出。 |
| GXM v2 零回读 | 3D 颜色留在 GPU 上完成合成，CPU 显存颜色合并耗时 **0 ms**。 |
| 应用层频率 | 200 次采样的 CPU、GPU、XBAR 读数均为 **444 / 222 / 166 MHz**。 |

本次有一轮真机运行通过[对战完整性检查](tools/check_fight.py)。步速衡量游戏进度。实际显示帧率、GPU 占用率和整局稳定性仍待验证。[测量方法](docs/BENCHMARKS.md#ps-vita-hardware-0225) · [测试记录](PROGRESS.md)

## 02.25 真机对战六阶段耗时

| 阶段 | 中位数 |
| --- | ---: |
| GS 几何与图形准备 | **588.8 ms** |
| EE 游戏逻辑与调度 | **326.0 ms** |
| VIF1 解包与 VU1 运算 | **267.6 ms** |
| GXM 提交 | 38.1 ms |
| 显示缩放与呈现 | 8.9 ms |
| CPU 显存颜色合并 | 0 ms |

第 1722–1781 步共 60 个样本，无跳步。不同线程的耗时会重叠，GXM 提交计时只覆盖 CPU 侧工作。对战期间 CPU 核心 2 的采样区间忙碌率峰值为 **98.85%**。EE 主工作线程占四个被测线程计数增量总和的 **81.53%**。

## 参与协作

1. **[GS 图形准备](CONTRIBUTING.md#gs-graphics-preparation)**。减少纹理与调色板（CLUT）的重复处理，定位慢帧中最耗时的 CPU 回退绘制。
2. **[EE 执行](CONTRIBUTING.md#ee-execution)**。测量前三个热点入口。单独验证 PATH1 无锁队列，保持指令包顺序。
3. **[VIF1 与 VU1 的 ARM NEON 优化](CONTRIBUTING.md#vif1-and-vu1-on-arm-neon)**。从 `0x00002C80` 入手，对照标量实现检查原生 C++ 和 NEON 的逐通道数值与标志位。

欢迎[发起 Issue](https://github.com/Senny0v0/ufe3-vita-lab/issues/new)，介绍想做的方向、合成测试或测量计划。没有掌机和游戏文件也可以从下方离线检查开始。

## 渲染路径

[v2 补丁](patches/native-gxm-v2.patch)把 3D 几何数据与对应的界面和 CPU 回退图层配对。[GXM 渲染器](src/ufe_gpu.c)使用三组缓冲完成合成并缩放到 960 × 544。CPU 图层全部变化时仍可能上传 560 KiB。界面遮挡、背景缺口、透明边缘、透视、雾和光照仍需修正。

## 在电脑上复算

在仓库根目录使用 Python 3.10 或更新版本运行以下四条命令。离线检查只用标准库，无需游戏文件、SDK 或掌机。

```sh
python -B tools/test_gxm.py
python -B tools/test_analyze.py
python -B tools/intro_timing.py
python -B tools/analyze.py
```

前两项应显示 `OK`。第三项复算 02.20 历史数据，应得到登场尾段 60 次更新、耗时 27.677652 秒。第四项应得到 698 版中位数 0.962 帧/秒。

[构建 02.25](BUILD.md) 需要[自备日版原盘及依赖](docs/clean_guest.md)。已发布的 02.20 ZIP 仍使用旧目录，解压该版本后请按包内说明操作。

## PS Vita 真机实拍

| 标题画面 | 角色选择 | 带贴图的 3D 登场 |
| :---: | :---: | :---: |
| [![PS Vita 真机标题画面](docs/images/vita-title.jpg)](docs/images/vita-title.jpg) | [![PS Vita 真机选人界面](docs/images/vita-select.jpg)](docs/images/vita-select.jpg) | [![PS Vita 真机怪兽登场](docs/images/vita-entrance.jpg)](docs/images/vita-entrance.jpg) |

三张照片均取自宣传片中的掌机实拍，点击可查看大图。预告片里的交手镜头来自限速 Vita3K。

## 致谢与声明

感谢 [ufe3-recomp](https://github.com/idiazraz/ufe3-recomp)、[PS2Recomp](https://github.com/ran-j/PS2Recomp) 和 [libvita2d](https://github.com/xerpi/libvita2d) 的开发者。详见[源码说明](NOTICE.md)、[许可证](LICENSE)和 [libvita2d 许可](libvita2d-license.txt)。

本项目由爱好者独立开发，与索尼、游戏权利方和上游维护者没有官方关联。仓库不含游戏资源、生成的游戏代码、掌机模块、密钥或安装包。

---

> 开发工具说明：本项目在开发与文档整理过程中使用了 AI 辅助工具（OpenAI Codex）。02.25 计时版已在 Vita3K 与 PS Vita 真机上测试。
