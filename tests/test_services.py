"""Focused tests for v0.1.1 service entry points and contracts."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tb2_ext.services import controller as controller_service
from tb2_ext.services import result_collector
from tb2_ext.services.common import ConfigError, request_json
from tb2_ext.services.contracts import (
    ContractError,
    build_decision_payload,
    build_telemetry_payload,
    validate_telemetry_payload,
)
from tb2_ext.services.telemetry_generator import load_config as load_generator_config


class ServiceConfigTests(unittest.TestCase):
    def test_generator_config_accepts_valid_environment(self) -> None:
        config = load_generator_config(
            {
                "TB2_EXT_EXPERIMENT_ID": "exp-001",
                "TB2_EXT_SAMPLE_COUNT": "2",
                "TB2_EXT_CONTROLLER_URL": "http://controller:8080",
                "TB2_EXT_SEED": "7",
                "TB2_EXT_START_SEQUENCE": "3",
                "TB2_EXT_HTTP_TIMEOUT_SECONDS": "1.5",
                "TB2_EXT_MAX_RETRIES": "1",
            }
        )

        self.assertEqual(config.experiment_id, "exp-001")
        self.assertEqual(config.seed, 7)
        self.assertEqual(config.sample_count, 2)
        self.assertEqual(config.start_sequence, 3)
        self.assertEqual(config.controller_url, "http://controller:8080")

    def test_generator_config_rejects_missing_required_environment(self) -> None:
        with self.assertRaisesRegex(ConfigError, "TB2_EXT_EXPERIMENT_ID is required"):
            load_generator_config({})

    def test_controller_config_rejects_invalid_mode(self) -> None:
        with self.assertRaisesRegex(ConfigError, "TB2_EXT_CONTROLLER_MODE"):
            controller_service.load_config(
                {
                    "TB2_EXT_EXPERIMENT_ID": "exp-001",
                    "TB2_EXT_CONTROLLER_MODE": "execute",
                    "TB2_EXT_COLLECTOR_URL": "http://collector:8081",
                }
            )

    def test_collector_check_config_fails_cleanly(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            exit_code = result_collector.main(["--check-config"])

        self.assertEqual(exit_code, 2)


class ContractTests(unittest.TestCase):
    def test_telemetry_payload_is_deterministic_and_seeded(self) -> None:
        first = build_telemetry_payload("exp-001", 9, 2)
        second = build_telemetry_payload("exp-001", 9, 2)

        self.assertEqual(first, second)
        self.assertEqual(first["schema_version"], "tb2-ext.telemetry.v1")
        self.assertEqual(first["experiment_id"], "exp-001")
        self.assertEqual(first["seed"], 9)
        self.assertEqual(first["timestamp"], "2026-01-01T00:00:02Z")

    def test_telemetry_contract_rejects_wrong_experiment(self) -> None:
        payload = build_telemetry_payload("exp-001", 0, 0)

        with self.assertRaisesRegex(ContractError, "experiment_id does not match"):
            validate_telemetry_payload(payload, "exp-002")

    def test_decision_payload_wraps_existing_reference_flow(self) -> None:
        telemetry = build_telemetry_payload("exp-001", 0, 2)
        decision = build_decision_payload(telemetry, "exp-001", "dry-run-control")

        self.assertEqual(decision["schema_version"], "tb2-ext.decision.v1")
        self.assertEqual(
            decision["message_id"], "exp-001:tb2-ext-cell-001:2"
        )
        self.assertFalse(decision["decision"]["executed"])
        self.assertEqual(decision["decision"]["kind"], "proposed-control")


class ServiceHttpTests(unittest.TestCase):
    def test_controller_forwards_decision_to_collector(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            result_path = Path(tmpdir) / "result.json"
            collector_state = result_collector.CollectorState(
                result_collector.CollectorConfig(
                    experiment_id="exp-001",
                    seed=0,
                    expected_count=1,
                    result_path=result_path,
                    timeout_seconds=1.0,
                    max_retries=0,
                    bind_host="127.0.0.1",
                    port=0,
                )
            )
            collector = _start_server(
                result_collector._build_handler(collector_state)
            )
            collector_url = f"http://127.0.0.1:{collector.server_port}"

            controller_state = controller_service.ControllerState(
                controller_service.ControllerConfig(
                    experiment_id="exp-001",
                    mode="dry-run-control",
                    collector_url=collector_url,
                    timeout_seconds=1.0,
                    max_retries=0,
                    bind_host="127.0.0.1",
                    port=0,
                )
            )
            controller = _start_server(
                controller_service._build_handler(controller_state)
            )
            controller_url = f"http://127.0.0.1:{controller.server_port}"
            try:
                ready = request_json("GET", f"{controller_url}/readyz", None, 1.0)
                self.assertEqual(ready.status, 200)
                self.assertIs(ready.body["ready"], True)

                telemetry = build_telemetry_payload("exp-001", 0, 2)
                response = request_json(
                    "POST", f"{controller_url}/v1/telemetry", telemetry, 1.0
                )

                self.assertEqual(response.status, 202)
                self.assertEqual(
                    response.body["message_id"], "exp-001:tb2-ext-cell-001:2"
                )
                artifact = json.loads(result_path.read_text())
                self.assertEqual(artifact["status"], "succeeded")
                self.assertEqual(artifact["accepted_count"], 1)
                self.assertEqual(artifact["records"][0]["warning"], "dry-run-only")
            finally:
                controller.shutdown()
                collector.shutdown()
                controller.server_close()
                collector.server_close()


def _start_server(handler: type) -> ThreadingHTTPServer:
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    except PermissionError as exc:
        raise unittest.SkipTest(f"loopback sockets are not permitted: {exc}") from exc
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


if __name__ == "__main__":
    unittest.main()
