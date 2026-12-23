"""Koşu kaydı ve karşılaştırma hesaplarının testleri."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "simulation"), str(ROOT / "scripts")]
from compare_results import compare  # noqa: E402
from run_recorder import RunRecorder, trip_metrics  # noqa: E402

TRIP = ('<tripinfo id="{}" depart="{}" arrival="{}" duration="{}" routeLength="{}" '
        'waitingTime="{}" waitingCount="{}" departDelay="{}"/>')


class ResultsTest(unittest.TestCase):
    def test_trip_metrics_include_unfinished_and_undeparted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tripinfo.xml"
            path.write_text("<tripinfos>" + TRIP.format("a", 0, 50, 50, 500, 10, 1, 0)
                            + TRIP.format("b", 60, -1, 40, 40, 30, 3, 5)
                            + TRIP.format("c", -1, -1, 0, 0, 0, 0, 15) + "</tripinfos>")
            m = trip_metrics(path, 100)
        self.assertEqual((m["finished"], m["unfinished"], m["not_departed"]), (1, 1, 1))
        self.assertEqual(m["throughput_per_hour"], 36)
        self.assertEqual(m["mean_waiting_time"], 20)   # (10 + 35 + 15) / 3
        self.assertEqual(m["mean_stops"], 2)
        self.assertEqual(m["mean_speed"], 6)           # 540 m / 90 sn

    def test_latency_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = RunRecorder(Path(tmp), {})
            recorder.add_applied({"last_produced_at": "2026-12-23T10:00:00+00:00",
                                  "received_at": "2026-12-23T10:00:02+00:00"},
                                 400, "2026-12-23T10:00:30+00:00")
        self.assertEqual(recorder.decisions[0]["delivery_latency"], 2)
        self.assertEqual(recorder.decisions[0]["end_to_end_latency"], 30)

    def test_improvement_direction(self):
        values = {"fixed": [10, 10], "adaptive": [8, 8]}
        self.assertEqual(compare(values, False)["improvement_percent"], 20)
        self.assertEqual(compare(values, True)["improvement_percent"], -20)


if __name__ == "__main__":
    unittest.main()
