import contextlib
import csv
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from beamline_bench.campaign import CASES, main, write_results


class CampaignRecordsTests(unittest.TestCase):
    def test_cli_records_a_failing_expectation_and_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch("sys.argv", ["bench-campaign", "--output", directory]),
                patch("beamline_bench.campaign.CASES", [replace(CASES[0], expected_state="READY")]),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(main(), 1)
            report = json.loads((Path(directory) / "campaign.json").read_text())
            result = report["results"][0]
            self.assertFalse(result["passed"])
            self.assertEqual(result["actual_state"], "TRIPPED")
            self.assertEqual(result["expected_state"], "READY")
            self.assertEqual(result["actuator_response_ms"], 80)
            with (Path(directory) / "campaign.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["passed"], "False")

    def test_partial_ros_failure_records_do_not_break_csv_export(self):
        with tempfile.TemporaryDirectory() as directory:
            write_results(
                [
                    {
                        "case": "startup_failure",
                        "passed": False,
                        "error": "no discovery",
                        "trace": {},
                    },
                    {
                        "case": "lost_signal",
                        "passed": True,
                        "actuator_response_ms": 90,
                        "trace": [],
                    },
                ],
                Path(directory),
                {"mode": "test"},
            )
            with (Path(directory) / "campaign.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["error"], "no discovery")
            self.assertEqual(rows[1]["actuator_response_ms"], "90")


if __name__ == "__main__":
    unittest.main()
