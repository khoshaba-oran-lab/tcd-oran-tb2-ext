"""Controller HTTP service entry point."""

from __future__ import annotations

import json
import os
import signal
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from tb2_ext.controller import ControllerMode

from .common import (
    ConfigError,
    HttpRequestError,
    read_base_url,
    read_float,
    read_int,
    read_optional_str,
    read_required_str,
    request_json_with_retries,
    run_main,
)
from .contracts import (
    ContractError,
    build_decision_payload,
    canonical_json,
    error_response,
    health_response,
    make_message_id,
)


@dataclass(frozen=True)
class ControllerConfig:
    experiment_id: str
    mode: str
    collector_url: str
    timeout_seconds: float
    max_retries: int
    bind_host: str
    port: int


@dataclass
class ControllerState:
    config: ControllerConfig
    telemetry_seen: dict[str, str] = field(default_factory=dict)
    decision_seen: dict[str, dict[str, Any]] = field(default_factory=dict)
    fatal_error: str | None = None

    def collector_ready(self) -> bool:
        if self.fatal_error is not None:
            return False
        try:
            response = request_json_with_retries(
                "GET",
                f"{self.config.collector_url}/readyz",
                None,
                self.config.timeout_seconds,
                self.config.max_retries,
            )
        except Exception:
            return False
        return response.status == 200 and response.body.get("ready") is True


def load_config(env: Mapping[str, str] | None = None) -> ControllerConfig:
    env = os.environ if env is None else env
    mode = read_required_str(env, "TB2_EXT_CONTROLLER_MODE")
    try:
        ControllerMode(mode)
    except ValueError as exc:
        choices = ", ".join(item.value for item in ControllerMode)
        raise ConfigError(f"TB2_EXT_CONTROLLER_MODE must be one of: {choices}") from exc
    return ControllerConfig(
        experiment_id=read_required_str(env, "TB2_EXT_EXPERIMENT_ID"),
        mode=mode,
        collector_url=read_base_url(env, "TB2_EXT_COLLECTOR_URL"),
        timeout_seconds=read_float(
            env, "TB2_EXT_HTTP_TIMEOUT_SECONDS", default=2.0, minimum_exclusive=0.0
        ),
        max_retries=read_int(env, "TB2_EXT_MAX_RETRIES", default=3, minimum=0),
        bind_host=read_optional_str(env, "TB2_EXT_BIND_HOST", "0.0.0.0"),
        port=read_int(env, "TB2_EXT_CONTROLLER_PORT", default=8080, minimum=1, maximum=65535),
    )


def run_server(config: ControllerConfig) -> int:
    state = ControllerState(config)
    handler = _build_handler(state)
    server = ThreadingHTTPServer((config.bind_host, config.port), handler)

    def stop(_signum: int, _frame: Any) -> None:
        server.shutdown()

    signal.signal(signal.SIGTERM, stop)
    print(
        f"controller listening on {config.bind_host}:{config.port} "
        f"for experiment {config.experiment_id}",
        flush=True,
    )
    server.serve_forever()
    server.server_close()
    return 1 if state.fatal_error else 0


def _build_handler(state: ControllerState) -> type[BaseHTTPRequestHandler]:
    class ControllerHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/healthz":
                collector_ready = state.collector_ready()
                self._send_json(
                    HTTPStatus.OK,
                    health_response(
                        "controller",
                        state.config.experiment_id,
                        ready=collector_ready,
                        status="ok" if state.fatal_error is None else "error",
                        details={
                            "collector_reachable": collector_ready,
                            "mode": state.config.mode,
                            "fatal_error": state.fatal_error,
                        },
                    ),
                )
                return
            if self.path == "/readyz":
                ready = state.collector_ready()
                self._send_json(
                    HTTPStatus.OK if ready else HTTPStatus.SERVICE_UNAVAILABLE,
                    health_response(
                        "controller",
                        state.config.experiment_id,
                        ready=ready,
                        status="ok" if ready else "starting",
                        details={
                            "collector_reachable": ready,
                            "mode": state.config.mode,
                            "fatal_error": state.fatal_error,
                        },
                    ),
                )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not-found"})

        def do_POST(self) -> None:
            if self.path != "/v1/telemetry":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not-found"})
                return
            body = self._read_json_body()
            if body is None:
                return
            try:
                message_id = make_message_id(
                    state.config.experiment_id,
                    str(body.get("cell_id", "")),
                    int(body.get("sequence_id", -1)),
                )
                body_key = canonical_json(body)
                previous = state.telemetry_seen.get(message_id)
                if previous is not None:
                    if previous != body_key:
                        self._send_json(
                            HTTPStatus.CONFLICT,
                            error_response(
                                state.config.experiment_id,
                                "duplicate-conflict",
                                "telemetry duplicate has conflicting body",
                                message_id,
                            ),
                        )
                        return
                    self._send_json(HTTPStatus.OK, state.decision_seen[message_id])
                    return
                decision = build_decision_payload(
                    body, state.config.experiment_id, state.config.mode
                )
            except (ContractError, ValueError, TypeError) as exc:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    error_response(
                        state.config.experiment_id,
                        "validation-failed",
                        str(exc),
                    ),
                )
                return

            try:
                response = request_json_with_retries(
                    "POST",
                    f"{state.config.collector_url}/v1/results",
                    decision,
                    state.config.timeout_seconds,
                    state.config.max_retries,
                )
            except HttpRequestError as exc:
                state.fatal_error = str(exc)
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    error_response(
                        state.config.experiment_id,
                        "collector-forwarding-failed",
                        state.fatal_error,
                        decision["message_id"],
                    ),
                )
                return
            if response.status not in {200, 202}:
                state.fatal_error = (
                    f"collector rejected {decision['message_id']} "
                    f"with HTTP {response.status}"
                )
                self._send_json(
                    HTTPStatus.BAD_GATEWAY,
                    error_response(
                        state.config.experiment_id,
                        "collector-forwarding-failed",
                        state.fatal_error,
                        decision["message_id"],
                    ),
                )
                return

            state.telemetry_seen[decision["message_id"]] = body_key
            state.decision_seen[decision["message_id"]] = decision
            self._send_json(HTTPStatus.ACCEPTED, decision)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"controller: {self.address_string()} - {format % args}", flush=True)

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

    return ControllerHandler


def _run(args: Any) -> int:
    config = load_config()
    if args.check_config:
        print("configuration ok")
        return 0
    return run_server(config)


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(argv, "Run the Tb2-ext controller HTTP service.", _run)


if __name__ == "__main__":
    sys.exit(main())
