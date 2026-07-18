"""Service contract shaping and validation."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from tb2_ext.flow import run_reference_flow
from tb2_ext.telemetry import Telemetry, TelemetryValidationError, synthetic_telemetry

ERROR_SCHEMA = "tb2-ext.error.v1"
TELEMETRY_SCHEMA = "tb2-ext.telemetry.v1"
DECISION_SCHEMA = "tb2-ext.decision.v1"
RESULT_SCHEMA = "tb2-ext.experiment-result.v1"
HEALTH_SCHEMA = "tb2-ext.health.v1"

MAX_SEED = 2_147_483_647


class ContractError(ValueError):
    """Raised when an HTTP message violates the documented contract."""


def make_message_id(experiment_id: str, cell_id: str, sequence_id: int) -> str:
    return f"{experiment_id}:{cell_id}:{sequence_id}"


def canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def build_telemetry_payload(
    experiment_id: str,
    seed: int,
    sequence_id: int,
) -> dict[str, Any]:
    payload = {
        "schema_version": TELEMETRY_SCHEMA,
        "experiment_id": experiment_id,
        "seed": seed,
    }
    payload.update(synthetic_telemetry(sequence_id))
    return payload


def validate_telemetry_payload(
    payload: Mapping[str, Any],
    expected_experiment_id: str,
) -> Telemetry:
    if payload.get("schema_version") != TELEMETRY_SCHEMA:
        raise ContractError("unsupported telemetry schema_version")
    experiment_id = _required_str(payload, "experiment_id")
    if experiment_id != expected_experiment_id:
        raise ContractError("experiment_id does not match configured experiment")
    _validate_seed(payload.get("seed"))
    _validate_optional_number(payload, "throughput_mbps", minimum=0.0)
    _validate_optional_number(payload, "latency_ms", minimum=0.0)
    _validate_optional_number(payload, "packet_loss_pct", minimum=0.0, maximum=100.0)
    try:
        return Telemetry.from_mapping(payload)
    except TelemetryValidationError as exc:
        raise ContractError(str(exc)) from exc


def build_decision_payload(
    telemetry_payload: Mapping[str, Any],
    expected_experiment_id: str,
    mode: str,
) -> dict[str, Any]:
    telemetry = validate_telemetry_payload(telemetry_payload, expected_experiment_id)
    flow_result = run_reference_flow(telemetry_payload, mode)
    return {
        "schema_version": DECISION_SCHEMA,
        "experiment_id": expected_experiment_id,
        "message_id": make_message_id(
            expected_experiment_id, telemetry.cell_id, telemetry.sequence_id
        ),
        "sequence_id": telemetry.sequence_id,
        "mode": flow_result["mode"],
        "input_telemetry": flow_result["input_telemetry"],
        "normalized_values": flow_result["normalized_values"],
        "decision": flow_result["decision"],
        "rationale": flow_result["rationale"],
    }


def validate_decision_payload(
    payload: Mapping[str, Any],
    expected_experiment_id: str,
) -> None:
    if payload.get("schema_version") != DECISION_SCHEMA:
        raise ContractError("unsupported decision schema_version")
    if _required_str(payload, "experiment_id") != expected_experiment_id:
        raise ContractError("experiment_id does not match configured experiment")
    mode = _required_str(payload, "mode")
    if mode not in {"observe", "advisory", "dry-run-control"}:
        raise ContractError("mode is not supported")
    telemetry_raw = _required_mapping(payload, "input_telemetry")
    try:
        telemetry = Telemetry.from_mapping(telemetry_raw)
    except TelemetryValidationError as exc:
        raise ContractError(str(exc)) from exc
    if payload.get("sequence_id") != telemetry.sequence_id:
        raise ContractError("sequence_id does not match input telemetry")
    expected_message_id = make_message_id(
        expected_experiment_id, telemetry.cell_id, telemetry.sequence_id
    )
    if payload.get("message_id") != expected_message_id:
        raise ContractError("message_id does not match deterministic key")
    normalized = _required_mapping(payload, "normalized_values")
    for name in ("active_ue_load", "dl_prb_utilization", "mean_rsrp_quality"):
        _validate_ratio(normalized.get(name), f"normalized_values.{name}")
    decision = _required_mapping(payload, "decision")
    if decision.get("executed") is not False:
        raise ContractError("decision.executed must be false")
    kind = decision.get("kind")
    if kind not in {"observation", "recommendation", "proposed-control"}:
        raise ContractError("decision.kind is not supported")
    if decision.get("state") not in {"nominal", "high-load"}:
        raise ContractError("decision.state is not supported")
    action = decision.get("action")
    if action is not None:
        if not isinstance(action, Mapping):
            raise ContractError("decision.action must be an object or null")
        if action.get("type") != "set-synthetic-load-target":
            raise ContractError("decision.action.type is not supported")
        if action.get("target") != telemetry.cell_id:
            raise ContractError("decision.action.target must match cell_id")
    if mode == "dry-run-control" and decision.get("execution_status") != "not-executed":
        raise ContractError("dry-run-control requires execution_status not-executed")
    if not isinstance(payload.get("rationale"), str) or not payload["rationale"].strip():
        raise ContractError("rationale must be a non-empty string")


def error_response(
    experiment_id: str,
    error_name: str,
    detail: str,
    message_id: str | None = None,
) -> dict[str, Any]:
    response = {
        "schema_version": ERROR_SCHEMA,
        "experiment_id": experiment_id,
        "error": error_name,
        "detail": detail,
    }
    if message_id is not None:
        response["message_id"] = message_id
    return response


def health_response(
    service: str,
    experiment_id: str,
    ready: bool,
    details: Mapping[str, Any],
    status: str | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": HEALTH_SCHEMA,
        "service": service,
        "status": status or ("ok" if ready else "starting"),
        "ready": ready,
        "experiment_id": experiment_id,
        "details": dict(details),
    }


@dataclass(frozen=True)
class ResultRecord:
    message_id: str
    sequence_id: int
    state: str
    decision_kind: str
    executed: bool
    action_type: str | None
    recommendation: str | None
    warning: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "message_id": self.message_id,
            "sequence_id": self.sequence_id,
            "state": self.state,
            "decision_kind": self.decision_kind,
            "executed": self.executed,
            "action_type": self.action_type,
            "recommendation": self.recommendation,
            "warning": self.warning,
        }


def record_from_decision(payload: Mapping[str, Any]) -> ResultRecord:
    decision = _required_mapping(payload, "decision")
    action = decision.get("action")
    action_type = action.get("type") if isinstance(action, Mapping) else None
    return ResultRecord(
        message_id=_required_str(payload, "message_id"),
        sequence_id=int(payload["sequence_id"]),
        state=_required_str(decision, "state"),
        decision_kind=_required_str(decision, "kind"),
        executed=bool(decision["executed"]),
        action_type=action_type,
        recommendation=decision.get("recommendation"),
        warning="dry-run-only" if action_type is not None else None,
    )


def build_result_artifact(
    experiment_id: str,
    seed: int,
    controller_mode: str,
    expected_count: int,
    duplicate_count: int,
    invalid_count: int,
    records: list[ResultRecord],
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    sorted_records = sorted(records, key=lambda record: record.sequence_id)
    succeeded = (
        len(sorted_records) == expected_count
        and invalid_count == 0
        and len(errors) == 0
    )
    max_sequence = sorted_records[-1].sequence_id if sorted_records else 0
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    completed_at = base + timedelta(seconds=max_sequence)
    return {
        "schema_version": RESULT_SCHEMA,
        "experiment_id": experiment_id,
        "seed": seed,
        "controller_mode": controller_mode,
        "status": "succeeded" if succeeded else "failed",
        "expected_count": expected_count,
        "accepted_count": len(sorted_records),
        "duplicate_count": duplicate_count,
        "invalid_count": invalid_count,
        "started_at": _format_utc(base),
        "completed_at": _format_utc(completed_at),
        "records": [record.to_dict() for record in sorted_records],
        "errors": errors,
    }


def write_result_artifact(path: Path, artifact: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f".{path.name}.tmp")
    temp_path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    os.replace(temp_path, path)


def can_write_result_path(path: Path) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        probe = path.with_name(f".{path.name}.probe")
        probe.write_text("ok\n")
        probe.unlink()
        return True
    except OSError:
        return False


def _required_str(payload: Mapping[str, Any], name: str) -> str:
    value = payload.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{name} must be a non-empty string")
    return value


def _required_mapping(payload: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    value = payload.get(name)
    if not isinstance(value, Mapping):
        raise ContractError(f"{name} must be an object")
    return value


def _validate_seed(value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ContractError("seed must be an integer")
    if value < 0 or value > MAX_SEED:
        raise ContractError(f"seed must be between 0 and {MAX_SEED}")


def _validate_optional_number(
    payload: Mapping[str, Any],
    name: str,
    minimum: float,
    maximum: float | None = None,
) -> None:
    if name not in payload:
        return
    value = payload[name]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or number < minimum:
        raise ContractError(f"{name} must be at least {minimum:g}")
    if maximum is not None and number > maximum:
        raise ContractError(f"{name} must be at most {maximum:g}")


def _validate_ratio(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise ContractError(f"{name} must be between 0 and 1")


def _format_utc(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")

