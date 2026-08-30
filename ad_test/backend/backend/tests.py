from datetime import datetime, timedelta
from unittest import TestCase

from .analytics import calculate_track_metrics


class TrackMetricsTests(TestCase):
    def test_module_one_and_two_metrics(self):
        start = datetime(2022, 1, 1, 8, 0, 0)
        points = [
            dict(gpstime=start, x=0, y=0, velocity=6, workstatus=True,
                 width=5, depth=350, depthstandard=300),
            dict(gpstime=start + timedelta(seconds=4), x=3, y=0, velocity=4,
                 workstatus=True, width=5, depth=300, depthstandard=300),
            dict(gpstime=start + timedelta(seconds=8), x=3, y=4, velocity=2,
                 workstatus=False, width=5, depth=301, depthstandard=300),
            dict(gpstime=start + timedelta(minutes=20), x=1003, y=4, velocity=8,
                 workstatus=True, width=5, depth=100, depthstandard=300),
        ]

        metrics = calculate_track_metrics(points)

        self.assertAlmostEqual(metrics.total_duration_h, 8 / 3600)
        self.assertAlmostEqual(metrics.work_duration_h, 4 / 3600)
        self.assertAlmostEqual(metrics.total_distance_km, 0.007)
        self.assertAlmostEqual(metrics.work_area_mu, 15 / 666.6666667)
        self.assertAlmostEqual(metrics.avg_work_speed_kmh, 6)
        self.assertAlmostEqual(metrics.depth_pass_rate, 50)
        self.assertAlmostEqual(metrics.productivity_mu_h, 10.125)
        self.assertAlmostEqual(metrics.time_utilization, 50)

    def test_empty_track_returns_zero_metrics(self):
        metrics = calculate_track_metrics([])
        self.assertTrue(all(value == 0 for value in metrics.rounded().values()))
