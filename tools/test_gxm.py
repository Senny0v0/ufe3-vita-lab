"""Fast checks for the public source bundle. No checkouts, SDK or disc needed."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import unittest

import build_gxm
import check_fight
import stage_report
from clean_guest_capture import KEYS, TICKS, check_log
from intro_timing import CAPPED_FIGHT_US, ENTRANCE_US, PRE_3D_MS, PRE_3D_UPDATES, summarize
from link_gxm import guard_definitions
from native_gxm import native, prepare
from repo_paths import NATIVE_MANIFEST, PATCHES, ROOT, SRC, VITA2D_LICENSE


class Bundle(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads(NATIVE_MANIFEST.read_text(encoding="utf8"))
        self.assertEqual((manifest["base_count"], manifest["stage_count"]), (189, 190))
        for patch, count in (("vita-runtime.patch", 26), ("battle-710.patch", 17),
                             ("native-gxm.patch", 7), ("handoff-720.patch", 5),
                             ("native-gxm-v2.patch", 15)):
            data = (PATCHES / patch).read_bytes().replace(b"\r\n", b"\n")
            self.assertEqual(hashlib.sha256(data).hexdigest(), manifest[patch]["sha256"])
            text = data.decode("utf8")
            files = re.findall(r"^diff --git a/(\S+) b/\1$", text, re.M)
            self.assertEqual(len(files), count)
            self.assertEqual(set(files), set(manifest[patch]["files"]))
            self.assertTrue(all(native(Path(f)) for f in files))
            self.assertNotIn("GIT binary patch", text)
            self.assertNotIn("\0", text)
        for path in ("ps2xRuntime/include/erx_tables.h", "ps2xRuntime/src/runner/entry.cpp",
                     "ps2xRuntime/include/ps2_recompiled_stubs.h", "ps2xIOP/src/../out.cpp"):
            self.assertFalse(native(Path(path)))

    def test_checkout_paths(self):
        inputs = build_gxm.VU_RULE_INPUTS
        self.assertEqual(len({path.name for path in inputs}), len(inputs))
        for path in (*inputs, SRC / "display.cpp", SRC / "manual_keys.h", SRC / "test_worker720.cpp", SRC / "test_stream.cpp"):
            self.assertTrue(path.is_file() and path.is_relative_to(ROOT), path.name)
        # Reject output under the whole repository before opening a checkout.
        with self.assertRaisesRegex(ValueError, "separate work directory"):
            prepare(ROOT.parent / "unavailable-source", ROOT / "data" / "private-build")

    def test_device_profile(self):
        changes = "\n".join(line[1:] for line in (PATCHES / "battle-710.patch").read_text(
            encoding="utf8").splitlines() if line.startswith("+") and not line.startswith("+++"))
        for expected in (KEYS, '"showcase-route", 710u', "workerStackBytes = 1024u * 1024u",
                         "pthread_attr_setstacksize", "pthread_join", "guestTick >= 1800u",
                         "guestTick >= 1860u", "manualLimit=3200u", "VITA_VU_SCALAR_FAST"):
            self.assertIn(expected, changes)
        self.assertNotIn("__wrap_time(", changes)
        self.assertNotIn("VITA_VU_ACC_FAST", changes)
        self.assertEqual(len(build_gxm.MODULES), 5)
        self.assertEqual((build_gxm.VERSION, build_gxm.TITLE_ID), ("02.25", "UFDR00001"))

    def test_handoff(self):
        patch = (PATCHES / "handoff-720.patch").read_text(encoding="utf8")
        self.assertCountEqual(re.findall(r"UFE_GUARD_WORD_(\d+)", patch), list("0123456"))
        for marker in ('"showcase-route", 720u', "sceKernelSignalSema", "sceKernelWaitSema",
                       "progress>=1330u && progress<1860u", "idle>=60000u", "dt<=5000u",
                       "device-load718.tsv", "progress719.txt"):
            self.assertIn(marker, patch)
        with self.assertRaisesRegex(ValueError, "SLPS_254"):
            guard_definitions(ROOT / "README.md")

    def test_stage_windows(self):
        header = "\t".join(stage_report.FIELDS) + "\n"
        lines = [f"100\t161\t60\t2\t{name}\t{idx}\t{idx+2}\n"
                 for idx, name in enumerate(stage_report.STAGES)]
        record = header + "".join(lines)
        bounds, values = stage_report.window(io.StringIO(record), 121)
        self.assertEqual(bounds, (100,161,60,2))
        self.assertEqual(values["display"], (5,7))
        for text, tick in ((record,99),(record+lines[0],120),(header+"".join(lines[:-1]),160)):
            with self.assertRaises(ValueError):
                stage_report.window(io.StringIO(text), tick)

    def test_measured_windows(self):
        self.assertAlmostEqual(PRE_3D_UPDATES * 1000 / PRE_3D_MS, 16.426, places=3)
        intro = summarize(ENTRANCE_US)
        self.assertEqual((intro["updates"], intro["seconds"]), (60, 27.677652))
        self.assertAlmostEqual(intro["updates_per_second"], 2.168, places=3)
        self.assertEqual(intro["p95_ms"], 483.739)
        self.assertEqual([round(128_000_000 / t, 3) for t in CAPPED_FIGHT_US], [0.952, 0.944])
        for invalid in ([], [1, 0], [-1], [True], [0.5]):
            with self.assertRaises(ValueError):
                summarize(invalid)

    def test_gpu_required(self):
        manifest = json.loads(NATIVE_MANIFEST.read_text(encoding="utf8"))
        self.assertEqual(manifest["gxm_version"], "02.14")
        self.assertEqual(build_gxm.VERSION, manifest["device_version"])
        file = "ps2xRuntime/include/runtime/gs/ufe_gpu.h"
        self.assertEqual(hashlib.sha256((SRC / "ufe_gpu.h").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                         manifest["native-gxm-v2.patch"]["files"][file][1])
        patch = (PATCHES / "native-gxm.patch").read_text(encoding="utf8")
        for key in ("ufeSceneOpen()", "ufeSceneHealthy()", "gxm-abort-start", "gxm-abort-frame", "gxm-required",
                    "gxm-fight-ticks", "gxm-draw-error", "ufe_gpu_probe", "ufe_gpu_draw", "ufe_gpu_end"):
            self.assertIn(key, patch)
        self.assertIn("sceGxmDraw", (SRC / "ufe_gpu.c").read_text(encoding="utf8"))
        self.assertIn("Sergi Granell", VITA2D_LICENSE.read_text(encoding="utf8"))

    def test_native_v2(self):
        c = (SRC / "ufe_gpu.c").read_text(encoding="utf8")
        hot = c.split("int ufe_gpu_end(void) {",1)[1].split("#else",1)[0]
        self.assertNotIn("sceGxmFinish", hot)
        self.assertNotIn("memcpy(pixels", hot)
        for key in ("sceGxmDisplayQueueAddEntry", "sceGxmEndScene(g.ctx,NULL,&s->fence)",
                    "blit(&s->layer", "blit(&s->ui", "g.next = (g.next+1)%SLOTS"):
            self.assertIn(key, hot)
        self.assertIn("sceGxmNotificationWait(&s->fence)", c)
        self.assertIn("SLOTS = 3", c)
        patch = (PATCHES / "native-gxm-v2.patch").read_text(encoding="utf8")
        for key in ("swap(published)", "published.swap(p->acquired)", "ufeSceneAcquire();",
                    "UFE_STAGE(EE)", "UFE_STAGE(VIF)", "UFE_STAGE(GS)", "UFE_STAGE(Merge)",
                    "ufe_stage::Submit", "job.finish(displayUs)"):
            self.assertIn(key, patch)
        self.assertIn("UFE_STAGE(Display)", (SRC / "display.cpp").read_text(encoding="utf8"))

    def test_vita_startup_clocks(self):
        patch = (PATCHES / "native-gxm-v2.patch").read_text(encoding="utf8")
        init = patch.split('vita_startup::mark("[init] 1 memory begin', 1)
        self.assertEqual(len(init), 2)
        block = init[0].rsplit("+#ifdef __vita__", 1)[-1].split("+#endif", 1)[0]
        self.assertIn("+#ifdef __vita__", init[0])
        self.assertIn("static const bool clocksLogged", block)
        clocks = [("Arm", "arm", 444), ("Bus", "bus", 222),
                  ("Gpu", "gpu", 222), ("GpuXbar", "xbar", 166)]
        calls = re.findall(r"scePower\w+ClockFrequency\(\d*\)", block)
        self.assertEqual(calls, [f"scePowerSet{k}ClockFrequency({mhz})" for k, _, mhz in clocks] +
                                [f"scePowerGet{k}ClockFrequency()" for k, _, _ in clocks])
        self.assertEqual(block.count("[power]"), 1)
        for _, key, mhz in clocks:
            self.assertIn(f"{key}_req={mhz} {key}_rc=%d {key}_mhz=%d", block)
        self.assertIn("vita_startup::writeRecord(", block)

    def test_uncached_entrance_alias(self):
        patch = (PATCHES / "native-gxm-v2.patch").read_text(encoding="utf8")
        additions = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))
        self.assertCountEqual(re.findall(r"UFE_GUARD_WORD_(\d+)", additions), ["7","8","9"])
        for check in ("translateAddress(c.table+4u)", "physicalSlot!=4u",
                      "word(ram,physicalSlot)!=0u", "prev.reads!=c.polls",
                      "Decision::nextLink", "Decision::parent"):
            self.assertIn(check, additions)

    def test_variants(self):
        self.assertEqual(build_gxm.variant(), ("fast", ()))
        self.assertEqual(build_gxm.variant(True), ("profile", ("-DUFE_PROFILE_STAGES",)))
        self.assertEqual(build_gxm.variant(False,True),
                         ("reference", ("-DUFE_PROFILE_STAGES", "-DUFE_REFERENCE")))

    def test_complete_route(self):
        markers = ["gxm-v2-init-00000000", "gxm-healthy-00000001", "gxm-fight-ticks-00000080",
                   "manual-pad-vsync-00000719", "showcase-stop-tick-00000755",
                   "trace-time-complete-00000079", "run-returned-00000000",
                   "run-scheduler-returned-00000000", "run-worker-joined-00000000",
                   "sync720-signal-errors-00000000"]
        self.assertEqual(check_fight.completion(markers), 1877)
        late = markers + ["intro-null-call-00000001", "intro-null-obj-00010040",
                          "intro-alias-offset-00000004", "intro-late-obj-00010040",
                          "intro-late-call-00000001", "intro-late-offset-00000004",
                          "intro-late-reads-00000670", "intro-late-last-00000671",
                          "intro-late-count-00000002"]
        self.assertEqual(check_fight.completion(late), 1877)
        for invalid in (late[:-1], late[:-1]+["intro-late-count-00000003"],
                        markers + ["intro-late-call-00000006"],
                        markers + ["ee-missing-to-00000000"], markers[:-3],
                        markers + ["ee-throw-tick-0000062e"],
                        markers + ["intro-no-progress-0000062e"], markers[:4] + markers[5:],
                        markers[:2]+["gxm-fight-ticks-00000000"]+markers[3:]):
            with self.assertRaises(ValueError):
                check_fight.completion(invalid)
        header = "\t".join(check_fight.HEADER)+"\n"
        points = [f"{i*1000}\t{i}\t7\t{i-10}\t{i*2}\t0\n" for i in range(1668,1797)]
        self.assertAlmostEqual(check_fight.interval(io.StringIO(header+"".join(points))), 0.128)
        for bad in (points[:-1], points[1:], points[:28]+points[29:], points+points[-1:],
                    points[:6]+[points[6].replace("\t7\t","\t8\t")]+points[7:]):
            with self.assertRaises(ValueError):
                check_fight.interval(io.StringIO(header+"".join(bad)))

    def test_replay_checks(self):
        # Synthetic counters exercise the parser without using a device log.
        lines = ["[pad-script] 15 entries", "[erx] start PL_00 base=00000001",
                 "[erx] start PL_24 base=00000002"]
        lines += [f"@tick {i} scene={7 if 1668 <= i < 1796 else 0}" for i in range(1, TICKS + 1)]
        with contextlib.redirect_stdout(io.StringIO()):
            check_log(lines)
        for case in (lines[1:], lines[:2] + lines[3:], lines[:-1],
                     [s.replace("@tick 1668 scene=7", "@tick 1668 scene=1") for s in lines]):
            with self.assertRaises(ValueError):
                check_log(case)


if __name__ == "__main__":
    unittest.main()
