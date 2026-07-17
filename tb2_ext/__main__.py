"""Command-line entry point for the Tb2-ext reference flow."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from .controller import ControllerMode
from .flow import run_synthetic_flow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run deterministic synthetic telemetry through a safe controller."
    )
    parser.add_argument(
        "--mode",
        choices=[mode.value for mode in ControllerMode],
        default=ControllerMode.OBSERVE.value,
        help="safe controller mode (default: observe)",
    )
    parser.add_argument(
        "--sequence",
        type=int,
        default=1,
        help="non-negative synthetic sample sequence (default: 1)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = run_synthetic_flow(mode=args.mode, sequence_id=args.sequence)
    except ValueError as exc:
        parser.error(str(exc))

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
