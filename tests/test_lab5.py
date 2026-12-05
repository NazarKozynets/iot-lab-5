import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analysis import clean_weather, compact_speed
from speed_measurements import parse_output, save_to_csv, speedtest


class SpeedTests(unittest.TestCase):
    def test_parse_real_cli_format(self):
        self.assertEqual(
            parse_output("Ping: 23.15 ms\nDownload: 42.5 Mbit/s\nUpload: 8.2 Mbit/s\n"),
            [23.15, 42.5, 8.2],
        )

    def test_failed_or_incomplete_output_is_not_a_measurement(self):
        for output in [
            "ERROR: HTTP 403",
            "Ping: 20 ms",
            "Ping: -2 ms\nDownload: 4 Mbit/s\nUpload: 5 Mbit/s",
        ]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                parse_output(output)

    def test_subprocess_failure_propagates(self):
        with patch("speed_measurements.subprocess.run") as run:
            run.return_value.returncode = 1
            run.return_value.stderr = "service unavailable"
            with self.assertRaisesRegex(RuntimeError, "service unavailable"):
                speedtest()

    def test_csv_append_and_compact_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "speed.csv"
            row = [
                "Ping:",
                12.5,
                "ms",
                "Download:",
                50,
                "Mbit/s",
                "Upload:",
                10,
                "Mbit/s",
                "2026-12-05 12:00:00",
            ]
            save_to_csv(row, file)
            save_to_csv(row, file)
            original, compact = compact_speed(file)
            self.assertEqual(original.shape, (2, 10))
            self.assertEqual(compact.shape, (2, 4))
            self.assertEqual(compact["Download (Mbit/s)"].tolist(), [50, 50])

    def test_wrong_units_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "speed.csv"
            save_to_csv(
                [
                    "Ping:",
                    12,
                    "s",
                    "Download:",
                    2,
                    "Mbit/s",
                    "Upload:",
                    3,
                    "Mbit/s",
                    "2026-12-05 12:00:00",
                ],
                file,
            )
            with self.assertRaises(ValueError):
                compact_speed(file)


class WeatherTests(unittest.TestCase):
    def test_exact_duplicates_removed_but_different_readings_kept(self):
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "weather.csv"
            header = [
                "stationname",
                "stationlocation",
                "datetime",
                "recordid",
                "roadsurfacetemperature",
                "airtemperature",
            ]
            a = ["A", "POINT (0 0)", "2026-06-16T09:00:00", 1, 212, 32]
            b = ["A", "POINT (0 0)", "2026-06-16T09:00:00", 2, 212, 50]
            with file.open("w", newline="", encoding="utf-8") as stream:
                csv.writer(stream).writerows([header, a, a, b])
            raw, clean = clean_weather(file)
            self.assertEqual(len(raw), 3)
            self.assertEqual(len(clean), 2)
            self.assertEqual(clean["roadsurfacetemperature_c"].tolist(), [100, 100])
            self.assertEqual(clean["airtemperature_c"].tolist(), [0, 10])


if __name__ == "__main__":
    unittest.main()
