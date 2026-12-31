"""Regression checks for the public timing data and analysis."""
import io
from pathlib import Path
import unittest

from analyze import HEADER, measure, read_runs, summarize


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with Path(__file__).with_name("battle.csv").open(encoding="ascii", newline="") as f:
            cls.groups = read_runs(f)

    def test_baseline(self):
        result = {(s, v): r for s, v, r in summarize(self.groups)}
        self.assertEqual(sum(r["n"] for (s, v), r in result.items() if s == 1), 15)
        self.assertEqual(round(result[1, 688]["fps"], 3), 0.831)
        self.assertEqual(round(result[1, 698]["fps_pct"], 2), 15.79)
        self.assertEqual(round(result[1, 698]["common_pct"], 2), 15.32)

    def test_same_slot_and_exclusive_end(self):
        # The last event in slot 1 is kept. Slot 3 falls exactly on the boundary.
        sample = [(1668 + i, us, slot, 688, 0)
                  for i, (us, slot) in enumerate([(0, 1), (5, 1), (17, 0), (25, 2), (40, 3)])]
        stats = measure(sample, 1672)
        self.assertAlmostEqual(stats["fps"], 50000)
        self.assertAlmostEqual(stats["ms95"], 0.020)
        self.assertAlmostEqual(stats["ticks"], 100000)

    def test_no_silent_drops(self):
        for line in ["1,1,688,1668,0,1,1,0", "1,1,688,1668,0,0,2,0", "bad,line"]:
            with self.assertRaises(ValueError):
                read_runs(io.StringIO(",".join(HEADER) + "\n" + line + "\n"))

    def test_full_speed_is_not_a_metric_default(self):
        self.assertTrue(all(measure(events)["fps"] < 30 for (s, _), events in self.groups.items() if s == 1))


if __name__ == "__main__":
    unittest.main()
