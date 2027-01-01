# Frame times and measurement rules

[Project overview](../README.md) · [简体中文](../README_zh.md) · [Hardware progress](../PROGRESS.md)

Use **FPS** for distinct displayed updates per wall-clock second and **steps/s** for guest progress. A step may submit no new image, and two changes can share a display slot. Count them separately. No complete fight has been measured on a physical PS Vita.

## Reproduce the summaries

Run both commands from the repository root with Python 3.10 or later.

```sh
python -B tools/intro_timing.py
python -B tools/analyze.py
```

[The timing script](../tools/intro_timing.py) contains anonymized 02.20 measurements. [The CSV analyzer](../tools/analyze.py) reads [the historical series](../data/battle.csv). They cover separate experiments. The 02.14 and 02.23 results below are recorded summaries.

## PS Vita hardware · 02.20

| Interval | Observed changes | Time | Updates/s |
| --- | ---: | ---: | ---: |
| Before the first effective 3D draw | 82 | 4.992 s | 16.426 |
| Tail of the textured entrance | 60 | 27.677652 s | 2.168 |

The display counter went from 654 to 736 between 100.032 and 105.024 seconds after startup. The first effective GXM draw followed at about 107.81 seconds. The trace does not identify the earlier screen precisely.

The entrance sample uses 61 consecutive display boundaries from ticks 1509 through 1569. The 60 intervals have a median of 467.126 ms and a nearest-rank P95 of 483.739 ms. That run stopped on a null indirect call before combat. A separate launch stalled in a white transition. The percentage next to FPS in the PSVshellPlus overlay reports CPU statistics. We have no direct measurement of Vita GPU occupancy.

## Capped Vita3K · GXM fight route

Vulkan at 1× with VSync, a process cap of 1.5 host logical cores and a worker duty target of 22.5%. The fight window starts at step 1668 and ends at the boundary at 1796. In 02.20 the script handed control over at step 1800 and stopped at 1860.

| Build | Run | Window | Wall time | Rate |
| --- | --- | --- | ---: | ---: |
| 02.20 | 1 | 128 guest steps | 134.428396 s | 0.952 steps/s |
| 02.20 | 2 | 128 guest steps | 135.595904 s | 0.944 steps/s |
| 02.23 local | Initial | 128 distinct updates | 123.828 s | Timing excluded¹ |
| 02.23 local | Repeat | 128 distinct updates | 131.728 s | 0.972 FPS |

¹ One of 51 input samples differed by one step in the initial 02.23 run. All 54 matched in the repeat. In each pair of runs, 373 draw records matched the reference and the three sampled frames were byte-identical. The host was also processing video during the 02.23 tests. These results cannot establish a hardware speedup.

### 02.14 GXM reference

The trailer's fight stills came from this capped, fixed-seed experiment. Its first run produced 128 distinct frames.

| First run | Observation |
| --- | --- |
| Wall time and throughput | 159.243 s, 0.804 FPS, P95 gap 1,867 ms |
| Work submitted | 128 scenes, 6,682 textured draws, 1,315,357 triangles, zero failed draws |
| Median time per step from submission to readback | 14.45 ms including thread handoff, copies and synchronization |
| Host process, 273 samples | Mean CPU use of 0.307 logical cores, busiest GPU engine averaged 0.28% |

| Worker duty target | Time for 128 steps | Distinct FPS | Worker time spent in deliberate waits |
| --- | ---: | ---: | ---: |
| 22.5% | 159.243 s | 0.804 | ~77.5% |
| 15% | 198.29 s | 0.646 | ~85% |
| 22.5% repeat | 125.60 s | 1.019 | ~77.5% |

Draw counts and covered pixels matched for each step across the three launches. Three fixed frame samples were byte-identical. Scheduling and host memory pressure affect timing. The two 02.20 runs fall within the observed 02.14 spread. The private device build omits the emulator pacing, captures and fixed calendar.

## Vita3K series 1 · CPU renderer

Each build changed one part of the control. Each row reports medians over three independent launches. The range covers all three runs. P95 is the median of each run's 95th percentile gap between changed images.

| Build | Change · 单项变化 | FPS | Range | P95 ms | vs 688 |
|---|---|---:|---:|---:|---:|
| 688 | Control · 基线 | 0.831 | 0.800–0.908 | 1585 | — |
| 691 | Palette reads · 调色板读取 | 0.801 | 0.755–0.823 | 1650 | −3.65% |
| 696 | Command grouping · 几何包合并 | 0.806 | 0.753–0.863 | 1535 | −2.99% |
| 697 | Coarser sampling · 大三角形低采样 | 0.779 | 0.637–0.816 | 1667 | −6.29% |
| 698 | Scalar VU1 math · VU1 浮点处理 | **0.962** | 0.813–1.001 | 1366 | **+15.79%** |

The controller script ends at tick 1779 in this series. Limiting every run to the first 111 scripted ticks still gives 698 a **15.32%** median advantage. The ranges overlap. Treat the ranking as a working choice. The three-run comparison cannot establish a reliable hardware speedup.

The GXM branch retained build 698's scalar VU1 math. Its graphics path, input checks and instrumentation changed. Compare variants within a series.

## Measurement contract for [battle.csv](../data/battle.csv)

- The historical first series used recompiled EE code, VIF1 transfers, VU1 AOT math, GIF packets and a CPU GS renderer.
- The historical CSV comes from an ARM application under Vita3K. The process was capped at 1.5 host logical cores and the game worker was budgeted at 225/1000 duty. Intentional waits count toward wall time. This is an approximate comparative load, with no cycle-accurate mapping to a 500 MHz CPU, 222 MHz GPU or 166 MHz XBAR.
- The same fight uses PL_00 and PL_24. Count changed RGB submissions in distinct virtual display slots from step 1668 inclusive to 1796 exclusive. The row at 1796 supplies the elapsed-time boundary. The 111-step check ends at 1779. A menu, a duplicate frame or a virtual refresh alone earns no credit.
- `series` and `run` identify a launch within a series. `variant` identifies the build. `tick` is the guest step. `us` is time since step 1668. `rgb_changed` marks a frame change. `slot` groups changes sharing a display slot, with 0 reserved for no change or the end boundary. `flags` is a bit mask. Bit 1 records virtual display clock drift, 2 indicates a low host-memory warning during the run, and 4 marks missing samples in the earlier selection interval. All compared fight windows are complete.
- [analyze.py](../tools/analyze.py) measures new images and guest steps separately. It uses the last change per slot and nearest-rank P95 for gaps. Compare builds within one series. Different hardware or test routes need separate baselines.

[Parser tests](../tools/test_analyze.py) exercise the timing rules. Keep platform, build ID, input alignment, display changes and guest progress in any new report. Do not attach raw traces or machine-specific paths.
