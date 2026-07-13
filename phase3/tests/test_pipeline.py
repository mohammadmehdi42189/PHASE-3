import csv
import json
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / "build" / "matrix_benchmark"


class Phase3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run(["make", "-C", str(ROOT)], check=True)

    def test_verification(self):
        result = subprocess.run(
            [str(BINARY), "--verify", "--size", "48", "--block-size", "16", "--seed", "42"],
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertIn("verification=passed", result.stdout)

    def test_json_output(self):
        result = subprocess.run(
            [
                str(BINARY),
                "--method",
                "blocked",
                "--size",
                "32",
                "--block-size",
                "8",
                "--repetitions",
                "2",
                "--warmup",
                "1",
                "--flush-mb",
                "1",
                "--json",
            ],
            check=True,
            text=True,
            capture_output=True,
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["duration_ms"] > 0 for row in rows))
        self.assertTrue(all(row["gflops"] > 0 for row in rows))

    def test_small_experiment(self):
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory) / "results"
            report = Path(directory) / "report"
            subprocess.run(
                [
                    "python3",
                    str(ROOT / "scripts" / "run_experiment.py"),
                    "--sizes",
                    "32",
                    "48",
                    "--block-sizes",
                    "8",
                    "16",
                    "--primary-block-size",
                    "16",
                    "--repeats",
                    "2",
                    "--warmup",
                    "1",
                    "--flush-mb",
                    "1",
                    "--perf",
                    "off",
                    "--results-dir",
                    str(results),
                ],
                check=True,
            )
            subprocess.run(
                [
                    "python3",
                    str(ROOT / "scripts" / "analyze_results.py"),
                    "--results-dir",
                    str(results),
                    "--output-dir",
                    str(report),
                ],
                check=True,
            )
            with (results / "timings.csv").open(encoding="utf-8") as source:
                rows = list(csv.DictReader(source))
            self.assertGreaterEqual(len(rows), 12)
            self.assertTrue((results / "novec_timings.csv").exists())
            self.assertTrue((report / "RESULTS.md").exists())
            self.assertTrue((report / "summary.csv").exists())
            self.assertTrue((report / "vectorization_control.csv").exists())
            self.assertTrue((report / "vectorization_control.png").exists())


if __name__ == "__main__":
    unittest.main()
