"""End-to-end orchestration for the Tb2-ext reference flow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .controller import ControllerMode, decide
from .telemetry import Telemetry, synthetic_telemetry


def run_reference_flow(
    raw_telemetry: Mapping[str, Any], mode: str | ControllerMode
) -> dict[str, Any]:
    """Validate, normalize, decide, and return a structured result."""
    selected_mode = _parse_mode(mode)
    telemetry = Telemetry.from_mapping(raw_telemetry)
    normalized = telemetry.normalized()
    decision, rationale = decide(telemetry, normalized, selected_mode)
    return {
        "decision": decision,
        "input_telemetry": telemetry.to_dict(),
        "mode": selected_mode.value,
        "normalized_values": normalized,
        "rationale": rationale,
        "sequence_id": telemetry.sequence_id,
    }


def run_synthetic_flow(
    mode: str | ControllerMode = ControllerMode.OBSERVE,
    sequence_id: int = 1,
) -> dict[str, Any]:
    """Run one deterministic synthetic sample through the complete flow."""
    return run_reference_flow(synthetic_telemetry(sequence_id), mode)


def _parse_mode(mode: str | ControllerMode) -> ControllerMode:
    try:
        return mode if isinstance(mode, ControllerMode) else ControllerMode(mode)
    except ValueError as exc:
        choices = ", ".join(item.value for item in ControllerMode)
        raise ValueError(f"mode must be one of: {choices}") from exc
