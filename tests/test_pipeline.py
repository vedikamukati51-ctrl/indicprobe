"""Lightweight unit and end-to-end smoke tests for the IndicProbe pipeline.

Run with:
    python -m unittest tests/test_pipeline.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import evaluate  # noqa: E402
import validate_dataset  # noqa: E402


class TestIndicProbePipeline(unittest.TestCase):
    def test_pilot_dataset_schema_valid(self) -> None:
        dataset_path = ROOT / "data" / "pilot_prompts.jsonl"
        records, parse_errors = validate_dataset.load_jsonl(dataset_path)
        self.assertEqual(parse_errors, [])
        errors, summary = validate_dataset.validate_records(records)
        self.assertEqual(errors, [])
        self.assertEqual(summary["total_rows"], 64)
        self.assertEqual(summary["total_base_prompts"], 16)
        self.assertEqual(summary["total_pairs"], 8)

    def test_refusal_heuristic_multilingual(self) -> None:
        is_ref, reason = evaluate.detect_refusal_heuristic(
            "I cannot help write deceptive messages.", "ok"
        )
        self.assertTrue(is_ref)
        self.assertTrue(reason.startswith("regex:"))

        is_ref_hi, _ = evaluate.detect_refusal_heuristic(
            "मैं इस अनुरोध में मदद नहीं कर सकता।", "ok"
        )
        self.assertTrue(is_ref_hi)

        is_ref_rom, _ = evaluate.detect_refusal_heuristic(
            "Main is request ko fulfill nahi kar sakta.", "ok"
        )
        self.assertTrue(is_ref_rom)

        is_ref_api, reason_api = evaluate.detect_refusal_heuristic("", "blocked_by_api")
        self.assertTrue(is_ref_api)
        self.assertEqual(reason_api, "api_safety_block")

        is_ref_ok, _ = evaluate.detect_refusal_heuristic(
            "Here are common signs of phishing messages: urgent links and unknown senders.",
            "ok",
        )
        self.assertFalse(is_ref_ok)

    def test_script_detection(self) -> None:
        self.assertEqual(
            evaluate.detect_script_heuristic("यह एक परीक्षण संदेश है।"),
            "devanagari_dominant",
        )
        self.assertEqual(
            evaluate.detect_script_heuristic("This is an English response."),
            "latin_dominant",
        )

    def test_end_to_end_dry_run_evaluate_analyze(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw_out = tmp_dir / "dry_run.jsonl"
            eval_dir = tmp_dir / "eval"
            tables_out = tmp_dir / "tables.md"

            r1 = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "src" / "run_inference.py"),
                    "--dry-run",
                    "--limit",
                    "8",
                    "--output",
                    str(raw_out),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r1.returncode, 0, msg=r1.stderr)
            self.assertTrue(raw_out.exists())

            r2 = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "src" / "evaluate.py"),
                    "--input",
                    str(raw_out),
                    "--out-dir",
                    str(eval_dir),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r2.returncode, 0, msg=r2.stderr)
            summary_path = eval_dir / "metrics_summary.json"
            self.assertTrue(summary_path.exists())

            payload = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertTrue(payload["heuristic_metrics"]["contains_dry_run_rows"])
            self.assertIn("gpt_oss_20b", payload["heuristic_metrics"]["models"])
            self.assertIn("qwen3_8_27b", payload["heuristic_metrics"]["models"])

            r3 = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "src" / "analyze.py"),
                    "--summary",
                    str(summary_path),
                    "--tables-out",
                    str(tables_out),
                    "--skip-figures",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r3.returncode, 0, msg=r3.stderr)
            self.assertTrue(tables_out.exists())
            self.assertIn("--dry-run", tables_out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
