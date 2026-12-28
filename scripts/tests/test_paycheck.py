"""Paycheck projection math — waypoint_job_check.paycheck_block.

Real-world anchor: Mason's Nov-2026 check was $900 + $244.10 commission
(= 10.85 booked hrs over 27 at the derived $22.50 rate). If these tests pass
but the stub disagrees later, the rate constant needs correcting.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import waypoint_job_check as wjc


class PaycheckBlockTest(unittest.TestCase):
    def _current(self, text):
        # "💵 **Check (est.):** $1,144.13 as it stands — ..."
        start = text.index("$") + 1
        end = text.index(" ", start)
        return float(text[start:end].replace(",", ""))

    def test_base_only_under_threshold(self):
        self.assertIn("$900.00", wjc.paycheck_block(20.0, 0.0))
        self.assertIn("no banked work", wjc.paycheck_block(20.0, 0.0))

    def test_at_threshold_exactly_no_commission(self):
        self.assertIn("$900.00", wjc.paycheck_block(27.0, 0.0))

    def test_over_threshold_commission(self):
        # 10.85 hrs over 27 at $22.50 = $244.125 -> the November check.
        text = wjc.paycheck_block(37.85, 0.0)
        # .2f formatting + float noise: allow a couple cents.
        self.assertAlmostEqual(self._current(text), 900 + 244.125, delta=0.02)

    def test_ceiling_with_banked(self):
        # 9.5 billed + 35.9 banked = 45.4 -> 18.4 over -> +$414.00 -> $1,314.00
        text = wjc.paycheck_block(9.5, 35.9)
        self.assertAlmostEqual(self._current(text), 900.00, places=2)
        self.assertIn("1,314.00", text)

    def test_banked_cannot_pull_below_threshold(self):
        # 9.5 billed + 2.0 banked still under 27: ceiling == current, no lift line.
        text = wjc.paycheck_block(9.5, 2.0)
        self.assertIn("$900.00", text)

    def test_loaned_hours_not_counted(self):
        # 31.5 booked, 1.7 loaned -> 29.8 paid -> 2.8 over at $22.50 = $63 -> $963.
        text = wjc.paycheck_block(31.5, 0.0, 1.7)
        self.assertAlmostEqual(self._current(text), 963.00, delta=0.02)
        self.assertIn("not counted", text)


if __name__ == "__main__":
    unittest.main()
