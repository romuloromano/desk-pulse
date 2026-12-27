import unittest
from unittest.mock import patch

import telemetry_collector as tc


class TestHardwareSensors(unittest.TestCase):
    def setUp(self):
        self.fake_lhm_tree = {
            "Text": "Sensor",
            "Children": [
                {
                    "Text": "DESKTOP-TEST",
                    "Children": [
                        {
                            "Text": "AMD Ryzen 5",
                            "Children": [
                                {
                                    "Text": "Temperatures",
                                    "Children": [
                                        {
                                            "Text": "Core (Tctl/Tdie)",
                                            "Type": "Temperature",
                                            "Value": "54,2 °C",
                                            "Children": [],
                                        }
                                    ],
                                },
                                {
                                    "Text": "Clocks",
                                    "Children": [
                                        {
                                            "Text": "CPU Core #1",
                                            "Type": "Clock",
                                            "Value": "4200 MHz",
                                            "Children": [],
                                        }
                                    ],
                                },
                            ],
                        },
                        {
                            "Text": "NVIDIA RTX",
                            "Children": [
                                {
                                    "Text": "Load",
                                    "Children": [
                                        {
                                            "Text": "GPU Core",
                                            "Type": "Load",
                                            "Value": "37,0 %",
                                            "Children": [],
                                        }
                                    ],
                                },
                                {
                                    "Text": "Temperatures",
                                    "Children": [
                                        {
                                            "Text": "GPU Core",
                                            "Type": "Temperature",
                                            "Value": "61,0 °C",
                                            "Children": [],
                                        }
                                    ],
                                },
                            ],
                        },
                    ],
                }
            ],
        }

    def test_extract_lhm_values_parses_temps_clocks_and_gpu(self):
        parsed = {"temperatures": {}, "clocks": {}, "gpu": {}}
        tc._extract_lhm_values(self.fake_lhm_tree, parsed)

        self.assertEqual(len(parsed["temperatures"]), 2)
        self.assertEqual(len(parsed["clocks"]), 1)
        self.assertEqual(len(parsed["gpu"]), 1)

        temp_values = list(parsed["temperatures"].values())
        self.assertIn("54,2 °C", temp_values)
        self.assertIn("61,0 °C", temp_values)

    def test_collect_hardware_sensors_uses_lhm_when_available(self):
        with patch.object(tc, "_fetch_lhm_sensors", return_value=self.fake_lhm_tree):
            gpu, temps = tc.collect_hardware_sensors()

        self.assertIsNotNone(gpu)
        self.assertIsNotNone(temps)
        self.assertEqual(len(gpu), 1)
        self.assertEqual(len(temps), 2)

    def test_collect_hardware_sensors_returns_none_when_offline_without_native_sensors(self):
        with (
            patch.object(tc, "_fetch_lhm_sensors", return_value=None),
            patch.object(tc.psutil, "sensors_temperatures", create=True, return_value={}),
        ):
            gpu, temps = tc.collect_hardware_sensors()

        self.assertIsNone(gpu)
        self.assertIsNone(temps)


if __name__ == "__main__":
    unittest.main()