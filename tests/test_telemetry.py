import unittest
from unittest.mock import patch

import telemetry_collector as tc


class TestEvaluateAlerts(unittest.TestCase):
    def setUp(self):
        self.rules = {
            "cpu_percent_threshold": 85.0,
            "ram_percent_threshold": 80.0,
            "disk_percent_threshold": 90.0,
            "process_ram_mb_threshold": 2048.0,
        }

    def test_no_alerts_when_below_thresholds(self):
        disks = [{"mount": "C:", "used_gb": 200.0, "total_gb": 500.0, "percent": 40.0}]
        procs = [{"pid": 1, "name": "Code.exe", "ram_mb": 600.0}]
        alerts = tc.evaluate_alerts(25.0, 50.0, disks, procs, self.rules)
        self.assertEqual(alerts, [])

    def test_cpu_and_ram_alerts(self):
        disks = [{"mount": "C:", "used_gb": 200.0, "total_gb": 500.0, "percent": 40.0}]
        alerts = tc.evaluate_alerts(85.0, 82.5, disks, [], self.rules)
        types = {a["type"] for a in alerts}
        self.assertEqual(types, {"cpu", "ram"})

    def test_multiple_disks_alert_only_offending_drive(self):
        disks = [
            {"mount": "C:", "used_gb": 460.0, "total_gb": 500.0, "percent": 92.0},
            {"mount": "D:", "used_gb": 10.0, "total_gb": 500.0, "percent": 2.0},
            {"mount": "E:", "used_gb": 400.0, "total_gb": 400.0, "percent": 100.0},
        ]
        alerts = tc.evaluate_alerts(10.0, 40.0, disks, [], self.rules)
        self.assertEqual(len(alerts), 2)
        messages = " | ".join(a["message"] for a in alerts)
        self.assertIn("C:", messages)
        self.assertIn("E:", messages)
        self.assertNotIn("D:", messages)

    def test_process_ram_alert_includes_process_name(self):
        procs = [
            {"pid": 10, "name": "ollama.exe", "ram_mb": 4096.0},
            {"pid": 20, "name": "explorer.exe", "ram_mb": 120.0},
        ]
        alerts = tc.evaluate_alerts(10.0, 40.0, [], procs, self.rules)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["type"], "process_ram")
        self.assertEqual(alerts[0]["process"], "ollama.exe")


class TestTelemetrySchema(unittest.TestCase):
    def test_collect_telemetry_contract(self):
        config = {
            "collection": {"interval_seconds": 2.0, "top_processes": 3},
            "alerts": {
                "cpu_percent_threshold": 85.0,
                "ram_percent_threshold": 80.0,
                "disk_percent_threshold": 90.0,
                "process_ram_mb_threshold": 2048.0,
            },
        }
        fake_disks = [{"mount": "C:", "used_gb": 100.0, "total_gb": 500.0, "percent": 20.0}]
        fake_procs = [{"pid": 1, "name": "python.exe", "ram_mb": 50.0}]

        with (
            patch.object(tc.psutil, "cpu_percent", return_value=12.5),
            patch.object(tc, "get_disks_usage", return_value=fake_disks),
            patch.object(tc, "get_top_processes", return_value=(fake_procs, [])),
        ):
            payload = tc.collect_telemetry(config)

        expected_keys = {
            "timestamp",
            "cpu_pct",
            "ram_pct",
            "ram_used_gb",
            "ram_total_gb",
            "disk_pct",
            "disks",
            "top_processes",
            "gpu",
            "temperatures",
            "alerts",
            "top_cpu_processes"
        }
        self.assertTrue(expected_keys.issubset(payload.keys()))
        self.assertEqual(payload["disk_pct"], 20.0)
        self.assertEqual(len(payload["disks"]), 1)
        self.assertIsInstance(payload["alerts"], list)


if __name__ == "__main__":
    unittest.main()