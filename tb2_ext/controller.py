"""Explainable, non-executing reference controller."""

from __future__ import annotations

from enum import Enum
from typing import Any

from .telemetry import Telemetry

HIGH_LOAD_UTILIZATION = 0.80
HIGH_LOAD_ACTIVE_UES = 20
SYNTHETIC_TARGET_UTILIZATION = 0.70


class ControllerMode(str, Enum):
    OBSERVE = "observe"
    ADVISORY = "advisory"
    DRY_RUN_CONTROL = "dry-run-control"


def decide(
    telemetry: Telemetry,
    normalized: dict[str, float],
    mode: ControllerMode,
) -> tuple[dict[str, Any], str]:
    """Classify load and shape a safe decision for the selected mode."""
    utilization = normalized["dl_prb_utilization"]
    high_load = (
        utilization >= HIGH_LOAD_UTILIZATION
        and telemetry.active_ues >= HIGH_LOAD_ACTIVE_UES
    )
    state = "high-load" if high_load else "nominal"

    threshold_detail = (
        f"utilization {utilization:.2f} "
        f"({'meets' if utilization >= HIGH_LOAD_UTILIZATION else 'below'} 0.80) and "
        f"active UEs {telemetry.active_ues} "
        f"({'meets' if telemetry.active_ues >= HIGH_LOAD_ACTIVE_UES else 'below'} 20)"
    )

    if mode is ControllerMode.OBSERVE:
        return (
            {
                "action": None,
                "executed": False,
                "kind": "observation",
                "state": state,
            },
            f"Observed {state} state: {threshold_detail}. No action is produced in observe mode.",
        )

    if mode is ControllerMode.ADVISORY:
        recommendation = (
            "review-capacity-relief" if high_load else "maintain-configuration"
        )
        return (
            {
                "executed": False,
                "kind": "recommendation",
                "recommendation": recommendation,
                "state": state,
            },
            (
                f"Recommended {recommendation}: {threshold_detail}. "
                "Advisory output cannot execute control."
            ),
        )

    action = (
        {
            "parameters": {
                "target_dl_prb_utilization": SYNTHETIC_TARGET_UTILIZATION,
            },
            "target": telemetry.cell_id,
            "type": "set-synthetic-load-target",
        }
        if high_load
        else None
    )
    return (
        {
            "action": action,
            "executed": False,
            "execution_status": "not-executed",
            "kind": "proposed-control",
            "state": state,
        },
        (
            f"Dry-run proposal derived from {state} state: {threshold_detail}. "
            "The synthetic proposal is explicitly not executed and no RAN control interface exists."
        ),
    )
