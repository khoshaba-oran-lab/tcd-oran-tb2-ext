"""Unit tests for the first executable Tb2-ext vertical slice."""

from __future__ import annotations

import unittest

from tb2_ext import TelemetryValidationError, run_reference_flow, run_synthetic_flow
from tb2_ext.telemetry import synthetic_telemetry


class ReferenceFlowTests(unittest.TestCase):
    def test_valid_telemetry_is_normalized(self) -> None:
        result = run_reference_flow(synthetic_telemetry(1), "observe")

        self.assertEqual(result["input_telemetry"]["sequence_id"], 1)
        self.assertEqual(
            result["normalized_values"],
            {
                "active_ue_load": 0.17,
                "dl_prb_utilization": 0.64,
                "mean_rsrp_quality": 0.36,
            },
        )

    def test_invalid_and_incomplete_telemetry_are_rejected(self) -> None:
        incomplete = synthetic_telemetry(1)
        del incomplete["mean_rsrp_dbm"]

        malformed = synthetic_telemetry(1)
        malformed["dl_prb_utilization_pct"] = 101.0

        with self.subTest("incomplete"):
            with self.assertRaisesRegex(
                TelemetryValidationError, "missing required telemetry fields"
            ):
                run_reference_flow(incomplete, "observe")

        with self.subTest("malformed"):
            with self.assertRaisesRegex(
                TelemetryValidationError, "must be between 0 and 100"
            ):
                run_reference_flow(malformed, "observe")

    def test_observe_mode_produces_no_action(self) -> None:
        decision = run_synthetic_flow("observe", 2)["decision"]

        self.assertEqual(decision["kind"], "observation")
        self.assertIsNone(decision["action"])
        self.assertFalse(decision["executed"])

    def test_advisory_mode_produces_recommendation(self) -> None:
        decision = run_synthetic_flow("advisory", 2)["decision"]

        self.assertEqual(decision["kind"], "recommendation")
        self.assertEqual(decision["recommendation"], "review-capacity-relief")
        self.assertFalse(decision["executed"])

    def test_dry_run_control_marks_action_as_not_executed(self) -> None:
        decision = run_synthetic_flow("dry-run-control", 2)["decision"]

        self.assertEqual(decision["kind"], "proposed-control")
        self.assertEqual(decision["action"]["type"], "set-synthetic-load-target")
        self.assertEqual(decision["execution_status"], "not-executed")
        self.assertFalse(decision["executed"])

    def test_output_is_deterministic(self) -> None:
        first = run_synthetic_flow("dry-run-control", 2)
        second = run_synthetic_flow("dry-run-control", 2)

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
