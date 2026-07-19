"""Result-collector HTTP service entry point."""

from __future__ import annotations

import json
import os
import signal
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .common import (
    ConfigError,
    read_float,
    read_int,
    read_optional_str,
    read_required_str,
    run_main,
)
from .contracts import (
    ContractError,
    ResultRecord,
    build_result_artifact,
    can_write_result_path,
    canonical_json,
    error_response,
    health_response,
    record_from_decision,
    validate_decision_payload,
    write_result_artifact,
)


@dataclass(frozen=True)
class CollectorConfig:
    experiment_id: str
    seed: int
    expected_count: int
    result_path: Path
    timeout_seconds: float
    max_retries: int
    bind_host: str
    port: int


@dataclass
class CollectorState:
    config: CollectorConfig
    decision_seen: dict[str, str] = field(default_factory=dict)
    records: dict[str, ResultRecord] = field(default_factory=dict)
    duplicate_count: int = 0
    invalid_count: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)
    fatal_error: str | None = None

    def ready(self) -> bool:
        return self.fatal_error is None and can_write_result_path(self.config.result_path)

    def write_artifact(self) -> None:
        artifact = build_result_artifact(
            experiment_id=self.config.experiment_id,
            seed=self.config.seed,
            controller_mode=self._controller_mode(),
            expected_count=self.config.expected_count,
            duplicate_count=self.duplicate_count,
            invalid_count=self.invalid_count,
            records=list(self.records.values()),
            errors=self.errors,
        )
        write_result_artifact(self.config.result_path, artifact)

    def _controller_mode(self) -> str:
        if self.records:
            first_record = next(iter(self.records.values()))
            for key, raw in self.decision_seen.items():
                if key == first_record.message_id:
                    decoded = json.loads(raw)
                    return str(decoded["mode"])
        return "unknown"


def load_config(env: Mapping[str, str] | None = None) -> CollectorConfig:
    env = os.environ if env is None else env
    result_path = Path(read_required_str(env, "TB2_EXT_RESULT_PATH"))
    return CollectorConfig(
        experiment_id=read_required_str(env, "TB2_EXT_EXPERIMENT_ID"),
        seed=read_int(env, "TB2_EXT_SEED", default=0, minimum=0, maximum=2_147_483_647),
        expected_count=read_int(env, "TB2_EXT_SAMPLE_COUNT", minimum=0),
        result_path=result_path,
        timeout_seconds=read_float(
            env, "TB2_EXT_HTTP_TIMEOUT_SECONDS", default=2.0, minimum_exclusive=0.0
        ),
        max_retries=read_int(env, "TB2_EXT_MAX_RETRIES", default=3, minimum=0),
        bind_host=read_optional_str(env, "TB2_EXT_BIND_HOST", "0.0.0.0"),
        port=read_int(env, "TB2_EXT_COLLECTOR_PORT", default=8081, minimum=1, maximum=65535),
    )


def run_server(config: CollectorConfig) -> int:
    state = CollectorState(config)
    if not state.ready():
        raise ConfigError(f"TB2_EXT_RESULT_PATH is not writable: {config.result_path}")
    state.write_artifact()
    handler = _build_handler(state)
    server = ThreadingHTTPServer((config.bind_host, config.port), handler)

    def stop(_signum: int, _frame: Any) -> None:
        try:
            state.write_artifact()
        finally:
            server.shutdown()

    signal.signal(signal.SIGTERM, stop)
    print(
        f"result-collector listening on {config.bind_host}:{config.port} "
        f"for experiment {config.experiment_id}",
        flush=True,
    )
    server.serve_forever()
    server.server_close()
    return 1 if state.fatal_error else 0


def _build_handler(state: CollectorState) -> type[BaseHTTPRequestHandler]:
    class CollectorHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/healthz":
                ready = state.ready()
                self._send_json(
                    HTTPStatus.OK,
                    health_response(
                        "result-collector",
                        state.config.experiment_id,
                        ready=ready,
                        status="ok" if state.fatal_error is None else "error",
                        details={
                            "result_path": str(state.config.result_path),
                            "writable": ready,
                            "fatal_error": state.fatal_error,
                        },
                    ),
                )
                return
            if self.path == "/readyz":
                ready = state.ready()
                self._send_json(
                    HTTPStatus.OK if ready else HTTPStatus.SERVICE_UNAVAILABLE,
                    health_response(
                        "result-collector",
                        state.config.experiment_id,
                        ready=ready,
                        status="ok" if ready else "error",
                        details={
                            "result_path": str(state.config.result_path),
                            "writable": ready,
                            "fatal_error": state.fatal_error,
                        },
                    ),
                )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not-found"})

        def do_POST(self) -> None:
            if self.path != "/v1/results":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not-found"})
                return
            body = self._read_json_body()
            if body is None:
                return
            try:
                validate_decision_payload(body, state.config.experiment_id)
                message_id = str(body["message_id"])
                body_key = canonical_json(body)
                previous = state.decision_seen.get(message_id)
                if previous is not None:
                    if previous == body_key:
                        state.duplicate_count += 1
                        state.write_artifact()
                        self._send_json(HTTPStatus.OK, {"status": "duplicate-accepted"})
                        return
                    state.invalid_count += 1
                    state.fatal_error = "result duplicate has conflicting body"
                    state.errors.append(
                        {
                            "message_id": message_id,
                            "error": "duplicate-conflict",
                            "detail": state.fatal_error,
                        }
                    )
                    state.write_artifact()
                    self._send_json(
                        HTTPStatus.CONFLICT,
                        error_response(
                            state.config.experiment_id,
                            "duplicate-conflict",
                            state.fatal_error,
                            message_id,
                        ),
                    )
                    return
                record = record_from_decision(body)
                state.decision_seen[message_id] = body_key
                state.records[message_id] = record
                state.write_artifact()
                self._send_json(
                    HTTPStatus.ACCEPTED,
                    {
                        "schema_version": "tb2-ext.result-acceptance.v1",
                        "experiment_id": state.config.experiment_id,
                        "message_id": message_id,
                        "status": "accepted",
                    },
                )
            except ContractError as exc:
                state.invalid_count += 1
                detail = str(exc)
                state.errors.append({"error": "validation-failed", "detail": detail})
                state.write_artifact()
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    error_response(
                        state.config.experiment_id,
                        "validation-failed",
                        detail,
                    ),
                )
            except OSError as exc:
                state.fatal_error = str(exc)
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    error_response(
                        state.config.experiment_id,
                        "result-write-failed",
                        state.fatal_error,
                    ),
                )

        def log_message(self, format: str, *args: Any) -> None:
            print(
                f"result-collector: {self.address_string()} - {format % args}",
                flush=True,
            )

        def _read_json_body(self) -> dict[str, Any] | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    error_response(
                        state.config.experiment_id,
                        "validation-failed",
                        "request body must be a JSON object",
                    ),
                )
                return None
            if not isinstance(body, dict):
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    error_response(
                        state.config.experiment_id,
                        "validation-failed",
                        "request body must be a JSON object",
                    ),
                )
                return None
            return body

        def _send_json(self, status: HTTPStatus, payload: Mapping[str, Any]) -> None:
            encoded = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    return CollectorHandler


def _run(args: Any) -> int:
    config = load_config()
    if args.check_config:
        if not can_write_result_path(config.result_path):
            raise ConfigError(f"TB2_EXT_RESULT_PATH is not writable: {config.result_path}")
        print("configuration ok")
        return 0
    return run_server(config)


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(argv, "Run the Tb2-ext result collector HTTP service.", _run)


if __name__ == "__main__":
    sys.exit(main())
