import unittest
from datetime import date, timedelta

from report import aggregate, demo, signals
from anomalies import detect_anomalies


class MetricsTest(unittest.TestCase):
    def test_exact_days_and_duplicate_visits(self):
        start = date(2025, 1, 1)
        days = [start + timedelta(days=n) for n in range(4)]
        events = [(start, 1, "join"), (start, 2, "join"), (days[1], 1, "visit")]
        rows = aggregate(events * 2, set(days))
        self.assertEqual(rows[0]["new_users"], 2)
        self.assertEqual(rows[0]["d1"], 0.5)
        self.assertEqual(rows[0]["d3"], 0)
        self.assertIsNone(rows[0]["d7"])
        self.assertIsNone(rows[1]["d1"])

    def test_gap_or_partial_invalidates_baseline(self):
        rows = demo()
        for day in rows:
            day["dau"], day["new_users"] = 200, 100
        rows[9]["dau"] = 100
        self.assertEqual(len(signals(rows)), 1)
        self.assertEqual(signals(rows[:5] + rows[6:]), [])
        obs = [dict(date=r["date"], value=r["dau"]) for r in rows]
        obs[5]["partial"] = True
        self.assertFalse(detect_anomalies({"series": [dict(metric_id="dau", rows=obs)]},
                                         requested_start=rows[0]["date"], requested_end=rows[9]["date"]))

    def test_demo_has_a_known_shock(self):
        self.assertTrue(any(s["date"] == "2025-01-17" and s["metric_id"] == "new_users"
                            and s["severity"] == "critical" for s in signals(demo())))

    def test_reject_duplicate_dates(self):
        rows = demo()
        with self.assertRaises(ValueError):
            signals(rows + rows[-1:])
