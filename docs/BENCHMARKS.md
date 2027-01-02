# Frame times and measurement rules

[Project overview](../README.md) · [简体中文](../README_zh.md) · [Hardware progress](../PROGRESS.md)

Use **steps/s** for guest progress and **FPS** for distinct displayed images per wall-clock second. A queued frame may repeat an image or never reach scanout.

## 02.26 Real-Hardware Deep Profile

**128-step combat, ticks 1668–1796.** On a physical PS Vita, one VU1 entry accounted for **96.08% of attributed VU1 time**. Texture and palette preparation cost **168.56 ms** in the median step. CPU rasterization had the largest spikes. These results come from an experimental profile build. The buildable runtime on `main` remains **02.25**.

| Measurement | One hardware run |
| --- | ---: |
| Scripted combat steps completed | 128/128 |
| Elapsed time and guest progress | 117.227 s · 1.092 steps/s |
| Median / P95 submission interval | 838.17 / 1,431.68 ms |
| Synchronization signal errors / early exits | 0 / 0 |
| CPU / GPU / XBAR, app readings | 444 / 222 / 166 MHz |

The [fight checker](../tools/check_fight.py) validated 129 consecutive submission boundaries, input handoff at tick 1808 and a scheduled stop at 1868. The 128 intervals run from tick 1668 up to the boundary at 1796. P95 uses nearest rank. This run measures guest progress. Displayed FPS and GPU occupancy remain unknown. The 02.25 and 02.26 runs have different instrumentation, so the timing difference alone cannot establish a speedup.

### VU1 entry 0x00002C80

| Image prefix | Entry | Calls | Mean per step | Share of attributed VU1 self time |
| --- | --- | ---: | ---: | ---: |
| `936c3474` | `0x00002C80` | 22,004 | 190.58 ms | **96.08%** |

The same entry accounted for **96.01%–97.07%** in two Vita3K profiles. The ranking agrees across platforms. The 190.58 ms figure divides this entry’s total self time by 128 steps. It covers many calls per step.

**First experiment.** Test a native C++ kernel against the [scalar helpers](../tools/vu_scalar_fast.py), then compare an ARM NEON implementation on Cortex-A9. Check lane masks, signed zeros, subnormals and flags with synthetic inputs. Report both kernel time and the full combat interval.

### GS preparation and rasterization

| GS sub-stage | Median ms/step | P95 ms/step |
| --- | ---: | ---: |
| Texture and CLUT decode / preparation | **168.56** | 171.33 |
| GIF parsing and arbitration | 79.60 | 81.45 |
| Lock and PATH1 queue waits | 69.92 | 196.20 |
| CPU software rasterization fallback | 58.95 | **713.93** |
| Geometry preparation and batching | 45.35 | 45.77 |

- **Repeated work.** Texture and color lookup table (CLUT) preparation recorded a median **4,946 calls/step**. Decoded-image lookups hit **99.77%** of the time, yet texture uploads still totaled **5.09 MiB/step**. Measure cache-hit work, palette validation and upload reuse separately. These counters describe different operations.
- **Long steps.** The CPU handled **10.81%** of routed triangles. CPU fallback peaked at **979.55 ms**. Across all 128 intervals, Pearson **r = 0.986** between fallback time and the corresponding submission gap. This association makes fallback a priority for tail latency. A controlled change is needed to establish causality.
- **Waiting.** The combined wait scope recorded **1,132,309 lock acquisitions** and **7,455 queue probes** across the segment. Separate lock contention from PATH1 queue delay before testing a lock-free design. Preserve packet ordering, barriers and backpressure.

Start with [triangle routing and the PATH1 patch](../patches/native-gxm-v2.patch), [GXM texture handling](../src/ufe_gpu.c) and the [worker test](../src/test_worker720.cpp). GS scopes on different workers can overlap. Adding medians does not yield wall time.

### EE dispatch hotspots

| Guest entry | Calls in 128 steps | Mean ms/call | EE self time |
| --- | ---: | ---: | ---: |
| `0x00338AC0` | 640 | 12.06 | 15.89% |
| `0x0033B138` | 5,248 | 1.173 | 12.68% |
| `0x003396D8` | 144,455 | 0.038 | 11.34% |

Together these entries account for **39.91% of attributed EE self time**. A separate measurement across 48 input-aligned load samples puts the EE thread at **74.11%** of the combined EE, raster, submission and display thread counter increments. This fraction measures the thread’s share of the tracked work. It cannot be added to a dispatch share.

**First experiment.** Trace the three entries privately, starting at `ufeDispatchTarget` in the [runtime patch](../patches/native-gxm-v2.patch). Compare reducing the cost of the slowest call with reducing dispatch overhead at the most frequent entry. Keep queue experiments separate so each change has a measurable effect.

[Contribution guide](../CONTRIBUTING.md) · Share original tests, implementation ideas and aggregate timings only. Keep generated or decompiled game code, raw logs and game assets private.

## PS Vita hardware 02.25

**One physical PS Vita completed the full scripted 128-step 3D fight segment in 129.484976 seconds (0.989 steps/s).** This was the native GXM v2 profile build with `UFE_PROFILE_STAGES` enabled. The [checker](../tools/check_fight.py) found all 129 consecutive submission boundaries from tick 1668 through 1796 in scene 7. The queue count rose by one at each step. The measured interval starts at the first boundary and ends at the last. It excludes the entrance and later manual control.

- Submission gaps had a median of **973.9 ms**, a nearest-rank P95 of **1,251.0 ms** and a maximum of **1,461.8 ms**. This run did not measure distinct displayed FPS.
- The GXM health check passed. Input handed over at tick 1805. The scheduled stop occurred at 1865, the scheduler returned and the worker joined. The run recorded no display faults or synchronization signal errors.
- **All 200 app samples** reported **444 / 222 / 166 MHz** for CPU / GPU / XBAR. The startup log failed to open on this device. The independent sampler has no bus column, so the bus frequency and the four setter return codes remain unverified. These readings cannot establish a physical 500 MHz CPU lock.

### Six stages on hardware

The window containing tick 1740 spans ticks **1722–1781**, entirely inside combat. It contains 60 samples and zero skipped ticks. Each row gives the median and nearest-rank P95 for that window, in milliseconds.

| Stage | Median | P95 | Timed work |
| --- | ---: | ---: | --- |
| GS geometry and graphics preparation | 588.8 | 839.5 | GIF handling, geometry, texture preparation, raster work and frame latch |
| EE game logic | 326.0 | 357.0 | Recompiled code, scheduler and IOP work outside nested stages |
| VIF1 / VU1 math | 267.6 | 280.6 | Unpack, AOT execution and fallback |
| GXM submission | 38.1 | 39.8 | Mailbox, slot waits and command encoding on the CPU |
| Display scaling and presentation | 8.9 | 11.7 | Layer staging, composition and display queue submission |
| CPU VRAM color merge | 0 | 0 | Native v2 omits this operation |

The zero-readback path keeps 3D color on the GPU. A fully changed CPU fallback layer can still require a 560 KiB **upload**. [Timers](../src/ufe_stages.h) exclude nested work on a thread, but different threads overlap. Do not sum the medians or infer GPU occupancy from submission time.

Over 53 load samples aligned by input progress to 1668–1796, system CPU core 2 peaked at **98.85%** busy for one sampling interval. The EE worker accounted for **81.53%** of the combined counter increments of the EE, raster, submission and display threads. These are different measures. The worker also performs work attributed to other stages. Profile the [GS, EE and VU1 hotspots](../CONTRIBUTING.md#choose-a-starting-point) individually.

### Check a new capture

Keep all three inputs from the same profile launch in a private directory. Use the new run's marker directory or a text list of its filenames. See [hardware capture](../BUILD.md#compare-on-hardware).

```sh
python3 -B tools/check_fight.py "$work/markers.txt" "$work/frames.tsv"
python3 -B tools/stage_report.py --tick 1740 "$work/stages-v2.tsv"
```

Verify the printed window and skipped count before comparing runs. Report repeated launches and failed runs. The preceding 02.24 device trace stopped advancing at input step 1666, before the measured interval. It provides no valid fight speed baseline. Both the code and clock readings changed.

真机 02.25 计时版跑完了全部 128 个脚本对战步，耗时 129.48 秒。上表是对战中段连续 60 次采样的统计。推进速度与实际显示帧率应分开测量。

## Earlier exit investigation

On a physical Vita, 02.24 accepted one verified empty callback at tick 1571, then submitted through tick 1582. The worker joined without a scheduler-return marker. GXM reported healthy, with zero fight ticks. This log does not include the exception type.

A capped 02.24 Vita3K run stopped at 1575 with the same missing marker. With allocation tracing in a diagnostic build, a 96 MiB heap failed to satisfy a 1,310,720-byte request in `GSCpuBackend::CopyFrameToHostRgba` at 1575. The allocator reported 1,747,824 free bytes in aggregate and a 9,608-byte top chunk. Two more 96 MiB runs caught `std::bad_alloc` during the fight. The emulator allocation failure does not establish the cause of the earlier Vita exit.

02.25 reuses presentation buffers, allocates active rows at a fixed pitch and links a 128 MiB heap. The 640 × 224 CPU surface uses 560 KiB. It supplies UI and fallback pixels to GXM. GPU color stays on the GPU. The build retains the three-slot display queue and removes repeated projection work on consecutive strip triangles, duplicate EE dispatch lookups and redundant VU replay copies. The VIF1 decoder now bulk-unpacks common contiguous formats.

One intermediate build finished the fight once, then stalled at input step 1666 on a later null call. The new check requires the same call site, translated empty slot, matching parent, same-poll predecessor and valid list link. A fast build reached the same object at consecutive input polls 1648 and 1649. Its original single-use guard accepted the first and stopped on the second. The revised guard permits that object once per advancing input poll with a fresh validated predecessor. A duplicate in one poll or a different object terminates the test. The route and its stop conditions are unchanged.

### Capped Vita3K runs · earlier 02.25 profiles

The corrected profile reproduced the early empty callback at tick 1579. The same object returned on 15 distinct input polls between 1648 and 1674. Each time the verified predecessor and parent matched. No duplicate was accepted within one poll. The route reached input handoff at tick 1817 and returned normally at 1877. The largest sampled live allocation total was **96.22 MiB**, above the previous heap limit. This is a periodic sample, not a peak measurement.

The checker confirmed all 129 consecutive fight submissions. The table shows median / P95 milliseconds for 60 samples at ticks 1693–1752 with no skipped ticks. Stage times on different threads can overlap.

| Run | 128 guest steps | Steps/s | EE | VIF1 and VU1 | GS | GXM | CPU merge | Display |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 30.113297 s | 4.251 | 81.70 / 289.57 | 42.74 / 180.50 | 59.17 / 266.85 | 2.69 / 6.43 | 0.00 / 0.00 | 0.31 / 0.86 |

This is a single capped run. Its 4.251 steps/s exceeds the earlier 3.918 steps/s by 8.5%, within the run-to-run variation below. It drew 3,921,199 triangles across the run compared with 2,819,265 previously. It cannot establish a repeatable gain or displayed FPS on hardware. The GXM column measures time on the submitting thread.

### Earlier 02.25 fast build on Vita3K

The first fast run got past entrance but recorded only 22 of 128 fight ticks. Its input stopped at step 1691. The EE dispatch log reports a missing target and a 60-second watchdog exit. The target falls inside an existing translation. The build has no dispatch case at that offset. This is a separate unresolved entry-point issue. No fallback redirects it to the enclosing function. GXM reported healthy and the offline checker correctly rejected the run. A second run of the same fast binary completed all 128 fight ticks and returned at 1877. Only markers are available for the fast build. One successful run out of two is insufficient to claim stability.

### Earlier trials on 02.25

Before the per-poll fix, a diagnostic build ran three times in sequence with the same 0.75 logical-core cap, Vulkan, 1× resolution, VSync and surface synchronization as the 02.24 comparison below. All three runs passed `tools/check_fight.py`, including 129 consecutive submission records (1668–1796), input handoff, stop at 1877 and scheduler return. None triggered the empty callback. The host test in [BUILD.md](../BUILD.md#test-the-worker-without-a-device) exercises both callback windows with synthetic words.

Each stage shows median / P95 in milliseconds in the 60-sample window covering tick 1740. The windows start at 1684, 1687 and 1733 respectively. All have zero missing ticks. Stage times can overlap.

| Run | 128 guest steps | Steps/s | EE | VIF1 and VU1 | GS | GXM | CPU merge | Display |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 38.241068 s | 3.347 | 71.61 / 316.02 | 34.20 / 196.22 | 40.77 / 379.19 | 2.20 / 19.71 | 0.00 / 0.00 | 0.31 / 0.75 |
| 2 | 28.804630 s | 4.444 | 77.01 / 296.19 | 33.89 / 182.05 | 57.38 / 259.04 | 2.83 / 26.65 | 0.00 / 0.00 | 0.35 / 1.03 |
| 3 | 37.377779 s | 3.424 | 64.21 / 249.42 | 31.44 / 177.51 | 174.26 / 396.00 | 2.68 / 6.97 | 0.00 / 0.00 | 0.31 / 0.56 |

The median fight rate was **3.424 steps/s** across three runs. The one completed 02.24 profile measured 3.918 steps/s. Only the second run beat that reference. It also recorded the same total GPU face and draw counts as the reference. Scheduling and scene timing vary, and these measurements do not establish an overall speedup. The largest variability is in GS work. EE, GS and VIF1/VU1 all merit further profiling. Displayed FPS and utilization on a real Vita remain unknown.

Before adding post-join diagnostics, two of four profile trials finished (33.121499 s and 30.857320 s). Two more stalled before the first 3D batch at guest tick 1361, input step 1348. This also happened with stage timing disabled. GXM stayed healthy, the EE counter stopped advancing, and the same debug PC appeared each time. The watchdog fired after 60 seconds. The diagnostic build only adds reporting after a stalled worker joins. Three completions do not establish that this intermittent stall is fixed.

上述模拟器实验与文首的 02.25 真机记录分开统计。修正后的计时版在模拟器上触发同类空回调并正常跑完全部 128 步对战，未出现原先的内存分配异常。仍需排查第 1361 步的间歇性停滞。推进速度与掌机每秒显示的不同画面数需分别测量。

## Native GXM v2 experiment · 02.24

**The table below uses capped Vita3K measurements.** See [build and hardware capture](../BUILD.md#compare-on-hardware). The older measurements below use separate build and pacing configurations.

The two completed runs used the same isolated Vulkan instance, 1× resolution, VSync, surface synchronization enabled, a hard process limit of 0.75 host logical cores and no guest duty limiter. This cap does not simulate Vita clocks. The display counters measure submissions and guest progress. They cannot tell whether every queued image was visibly different.

| Guest interval | Synchronous reference | Native v2 with stage counters |
|---|---:|---:|
| Entrance, ticks 1509–1569 | 8.005295 s | 6.633197 s |
| Fight, ticks 1668–1796 | 40.664075 s | 32.671911 s |
| Fight progress | 3.148 steps/s | 3.918 steps/s |

Both traces had all 129 fight boundaries. The 24.5% difference in step rate is one completed pair, with different scheduling and no fixed random seed. A previous v2 run stopped at the pre-fight callback check. The final v2 build includes an additional check for the observed RAM mirror. Neither completed run hit the null callback, so these runs cannot confirm that the change fixes it on hardware. The reference was recorded before the additional check.

The following windows cover tick 1740. They have 60 samples each and no skipped ticks. Times are exclusive within a thread. Different threads can overlap. Queueing time excludes asynchronous scanout. The v2 merge stage is absent.

| Stage | Reference median / P95 (µs), 1720–1779 | V2 median / P95 (µs), 1716–1775 |
|---|---:|---:|
| EE and scheduler | 73,159 / 242,465 | 73,266 / 282,413 |
| VIF1 and VU1 | 45,952 / 228,001 | 47,636 / 241,041 |
| GS and geometry | 136,287 / 304,036 | 63,027 / 296,565 |
| GXM handoff and submission | 27,482 / 33,500 | 2,602 / 5,247 |
| CPU color merge | 1,059 / 1,308 | 0 / 0 |
| Display | 8,052 / 168,748 | 480 / 870 |

For comparison, the original **hardware 02.20 entrance** log has a median 24.866 ms from GXM handoff through readback and 8.241 ms of CPU merge for 60 batches starting at tick 1509. Those two stages account for 1.982 s of measured work across the 27.678 s display interval. Even completely removing both costs would leave substantial work on the CPU.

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
