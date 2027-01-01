"""Fast checks for the public source bundle. No checkouts, SDK or disc needed."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import unittest

import build_gxm
from clean_guest_capture import KEYS, TICKS, check_log
from intro_timing import CAPPED_FIGHT_US, ENTRANCE_US, PRE_3D_MS, PRE_3D_UPDATES, summarize
from link_gxm import guard_definitions
from native_gxm import HERE, native


class Bundle(unittest.TestCase):
    def test_manifest(self):
        manifest = json.loads((HERE / "native.json").read_text(encoding="utf8"))
        self.assertEqual((manifest["base_count"], manifest["stage_count"]), (189, 190))
        for patch, count in (("vita-runtime.patch", 26), ("battle-710.patch", 17),
                             ("native-gxm.patch", 7), ("handoff-720.patch", 5)):
            data = (HERE / patch).read_bytes().replace(b"\r\n", b"\n")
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

    def test_device_profile(self):
        changes = "\n".join(line[1:] for line in (HERE / "battle-710.patch").read_text(
            encoding="utf8").splitlines() if line.startswith("+") and not line.startswith("+++"))
        for expected in (KEYS, '"showcase-route", 710u', "workerStackBytes = 1024u * 1024u",
                         "pthread_attr_setstacksize", "pthread_join", "guestTick >= 1800u",
                         "guestTick >= 1860u", "manualLimit=3200u", "VITA_VU_SCALAR_FAST"):
            self.assertIn(expected, changes)
        self.assertNotIn("__wrap_time(", changes)
        self.assertNotIn("VITA_VU_ACC_FAST", changes)
        self.assertEqual(len(build_gxm.MODULES), 5)
        self.assertEqual((build_gxm.VERSION, build_gxm.TITLE_ID), ("02.20", "UFDR00001"))

    def test_handoff(self):
        patch = (HERE / "handoff-720.patch").read_text(encoding="utf8")
        self.assertCountEqual(re.findall(r"UFE_GUARD_WORD_(\d+)", patch), list("0123456"))
        for marker in ('"showcase-route", 720u', "sceKernelSignalSema", "sceKernelWaitSema",
                       "progress>=1330u && progress<1860u", "idle>=60000u", "dt<=5000u",
                       "device-load718.tsv", "progress719.txt"):
            self.assertIn(marker, patch)
        with self.assertRaisesRegex(ValueError, "SLPS_254"):
            guard_definitions(HERE / "README.md")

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
        manifest = json.loads((HERE / "native.json").read_text(encoding="utf8"))
        self.assertEqual(manifest["gxm_version"], "02.14")
        self.assertEqual(build_gxm.VERSION, manifest["device_version"])
        file = "ps2xRuntime/include/runtime/gs/ufe_gpu.h"
        self.assertEqual(hashlib.sha256((HERE/"ufe_gpu.h").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                         manifest["native-gxm.patch"]["files"][file][1])
        patch = (HERE / "native-gxm.patch").read_text(encoding="utf8")
        for key in ("ufeSceneOpen()", "ufeSceneHealthy()", "gxm-abort-start", "gxm-abort-frame", "gxm-required",
                    "gxm-fight-ticks", "gxm-draw-error", "ufe_gpu_probe", "ufe_gpu_draw", "ufe_gpu_end"):
            self.assertIn(key, patch)
        self.assertIn("sceGxmDraw", (HERE / "ufe_gpu.c").read_text(encoding="utf8"))
        self.assertIn("Sergi Granell", (HERE / "libvita2d-license.txt").read_text(encoding="utf8"))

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
