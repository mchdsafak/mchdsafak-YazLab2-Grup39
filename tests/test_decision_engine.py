"""Karar mantığının testleri: python -m unittest discover tests"""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "control"))
from decision_engine import DecisionEngine, next_level  # noqa: E402

CONFIG = {
    "smoothing_windows": 2, "consecutive_windows": 3, "min_control_interval": 120,
    "min_records": 8, "reset_gap": 60, "exit_ratio": 0.6,
    "thresholds": {"main": {"medium": 6, "high": 10}, "side": {"medium": 3, "high": 5}},
    "plans": {"main": "main_priority", "side": "side_priority", "none": "fixed"},
}
START = datetime(2026, 12, 22, tzinfo=timezone.utc)


def feed(engine, index, main, side, records=10):
    """Bir pencerenin iki kolunu gönderir, çıkan kararı döndürür."""
    start = START + timedelta(seconds=10 * index)
    end = (start + timedelta(seconds=10)).isoformat()
    results = [engine.process({
        "run_id": "test_adaptive_1", "junction_id": "noyan", "approach": approach,
        "window_start": start.isoformat(), "window_end": end, "last_produced_at": end,
        "record_count": records, "avg_queue_length": queue,
    }) for approach, queue in (("main", main), ("side", side))]
    return results[0] or results[1]


class DecisionEngineTest(unittest.TestCase):
    def setUp(self):
        self.engine = DecisionEngine(CONFIG)

    def plans(self, windows):
        found = [(i, feed(self.engine, i, *w)) for i, w in enumerate(windows)]
        return [(i, d["signal_plan"]) for i, d in found if d]

    def test_needs_consecutive_windows(self):
        # İlk ortalama 1. pencerede oluşur; 1, 2, 3 üst üste yoğun -> 3'te karar
        self.assertEqual(self.plans([(20, 0)] * 6), [(3, "main_priority")])

    def test_side_congestion(self):
        self.assertEqual(self.plans([(0, 9)] * 6), [(3, "side_priority")])

    def test_short_peak_is_ignored(self):
        self.assertEqual(self.plans([(0, 0), (0, 0), (20, 0), (0, 0), (0, 0), (0, 0)]), [])

    def test_both_congested_keeps_fixed(self):
        self.assertEqual(self.plans([(20, 9)] * 8), [])

    def test_min_control_interval(self):
        # 3. pencerede karar; yoğunluk hemen bitse de 12 pencere (120 sn) beklenir
        self.assertEqual(self.plans([(20, 0)] * 4 + [(0, 0)] * 16),
                         [(3, "main_priority"), (15, "fixed")])

    def test_repeated_and_partial_windows_count_once(self):
        # Spark aynı pencereyi yarım ve tekrar tekrar gönderse de bir kez sayılır
        for _ in range(10):
            self.assertIsNone(feed(self.engine, 0, 20, 0, records=4))
            self.assertIsNone(feed(self.engine, 0, 20, 0))
        self.assertIsNone(feed(self.engine, 1, 20, 0))

    def test_hysteresis(self):
        limits = CONFIG["thresholds"]["main"]
        self.assertEqual(next_level(7, "low", limits, 0.6), "medium")
        self.assertEqual(next_level(7, "high", limits, 0.6), "high")
        self.assertEqual(next_level(5, "high", limits, 0.6), "medium")
        self.assertEqual(next_level(3, "medium", limits, 0.6), "low")


if __name__ == "__main__":
    unittest.main()
