"""Telemetry data model, validation, normalization, and synthetic input."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

_REQUIRED_FIELDS = {
    "cell_id",
    "sequence_id",
    "timestamp",
    "dl_prb_utilization_pct",
    "active_ues",
    "mean_rsrp_dbm",
}


class TelemetryValidationError(ValueError):
    """Raised when a telemetry sample is incomplete or malformed."""


@dataclass(frozen=True)
class Telemetry:
    """Validated telemetry for one synthetic cell sample."""

    cell_id: str
    sequence_id: int
    timestamp: str
    dl_prb_utilization_pct: float
    active_ues: int
    mean_rsrp_dbm: float

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "Telemetry":
        if not isinstance(raw, Mapping):
            raise TelemetryValidationError("telemetry must be a mapping")

        missing = sorted(_REQUIRED_FIELDS - raw.keys())
        if missing:
            raise TelemetryValidationError(
                f"missing required telemetry fields: {', '.join(missing)}"
            )

        cell_id = raw["cell_id"]
        if not isinstance(cell_id, str) or not cell_id.strip():
            raise TelemetryValidationError("cell_id must be a non-empty string")

        sequence_id = _validate_integer(raw["sequence_id"], "sequence_id", 0, None)
        timestamp = _validate_timestamp(raw["timestamp"])
        utilization = _validate_number(
            raw["dl_prb_utilization_pct"],
            "dl_prb_utilization_pct",
            0.0,
            100.0,
        )
        active_ues = _validate_integer(raw["active_ues"], "active_ues", 0, 1024)
        rsrp = _validate_number(raw["mean_rsrp_dbm"], "mean_rsrp_dbm", -140.0, -40.0)

        return cls(
            cell_id=cell_id.strip(),
            sequence_id=sequence_id,
            timestamp=timestamp,
            dl_prb_utilization_pct=utilization,
            active_ues=active_ues,
            mean_rsrp_dbm=rsrp,
        )

    def to_dict(self) -> dict[str, str | int | float]:
        return asdict(self)

    def normalized(self) -> dict[str, float]:
        """Return stable ratios suitable for the reference decision rule."""
        signal_quality = (self.mean_rsrp_dbm + 120.0) / 50.0
        return {
            "active_ue_load": round(min(self.active_ues / 100.0, 1.0), 3),
            "dl_prb_utilization": round(self.dl_prb_utilization_pct / 100.0, 3),
            "mean_rsrp_quality": round(min(max(signal_quality, 0.0), 1.0), 3),
        }


def synthetic_telemetry(sequence_id: int = 1) -> dict[str, str | int | float]:
    """Create a deterministic sample; the same sequence always yields the same data."""
    sequence_id = _validate_integer(sequence_id, "sequence_id", 0, None)
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(
        seconds=sequence_id
    )
    return {
        "cell_id": "tb2-ext-cell-001",
        "sequence_id": sequence_id,
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "dl_prb_utilization_pct": float(45 + (sequence_id * 19) % 51),
        "active_ues": 10 + (sequence_id * 7) % 41,
        "mean_rsrp_dbm": float(-105 + (sequence_id * 3) % 26),
    }


def _validate_number(value: Any, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TelemetryValidationError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise TelemetryValidationError(
            f"{name} must be between {minimum:g} and {maximum:g}"
        )
    return number


def _validate_integer(
    value: Any, name: str, minimum: int, maximum: int | None
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TelemetryValidationError(f"{name} must be an integer")
    if value < minimum or (maximum is not None and value > maximum):
        upper = f" and {maximum}" if maximum is not None else ""
        raise TelemetryValidationError(f"{name} must be between {minimum}{upper}")
    return value


def _validate_timestamp(value: Any) -> str:
    if not isinstance(value, str):
        raise TelemetryValidationError("timestamp must be an ISO 8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TelemetryValidationError("timestamp must be an ISO 8601 string") from exc
    if parsed.tzinfo is None:
        raise TelemetryValidationError("timestamp must include a timezone")
    return value
