"""Finite telemetry-generator service entry point."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .common import (
    ConfigError,
    HttpRequestError,
    read_base_url,
    read_float,
    read_int,
    read_required_str,
    request_json_with_retries,
    run_main,
)
from .contracts import build_telemetry_payload


@dataclass(frozen=True)
class GeneratorConfig:
    experiment_id: str
    seed: int
    sample_count: int
    start_sequence: int
    controller_url: str
    timeout_seconds: float
    max_retries: int


def load_config(env: Mapping[str, str] | None = None) -> GeneratorConfig:
    env = os.environ if env is None else env
    return GeneratorConfig(
        experiment_id=read_required_str(env, "TB2_EXT_EXPERIMENT_ID"),
        seed=read_int(env, "TB2_EXT_SEED", default=0, minimum=0, maximum=2_147_483_647),
        sample_count=read_int(env, "TB2_EXT_SAMPLE_COUNT", minimum=0),
        start_sequence=read_int(
            env, "TB2_EXT_START_SEQUENCE", default=0, minimum=0
        ),
        controller_url=read_base_url(env, "TB2_EXT_CONTROLLER_URL"),
        timeout_seconds=read_float(
            env, "TB2_EXT_HTTP_TIMEOUT_SECONDS", default=2.0, minimum_exclusive=0.0
        ),
        max_retries=read_int(env, "TB2_EXT_MAX_RETRIES", default=3, minimum=0),
    )


def run_generator(config: GeneratorConfig) -> int:
    ready_url = f"{config.controller_url}/readyz"
    response = request_json_with_retries(
        "GET", ready_url, None, config.timeout_seconds, config.max_retries
    )
    if response.status != 200 or response.body.get("ready") is not True:
        raise HttpRequestError(
            f"controller readiness failed with HTTP {response.status}: {response.body}"
        )

    telemetry_url = f"{config.controller_url}/v1/telemetry"
    for offset in range(config.sample_count):
        sequence_id = config.start_sequence + offset
        payload = build_telemetry_payload(
            config.experiment_id, config.seed, sequence_id
        )
        response = request_json_with_retries(
            "POST",
            telemetry_url,
            payload,
            config.timeout_seconds,
            config.max_retries,
        )
        if response.status not in {200, 202}:
            raise HttpRequestError(
                f"telemetry sequence {sequence_id} rejected with HTTP "
                f"{response.status}: {response.body}"
            )
        print(json.dumps(response.body, sort_keys=True))
    return 0


def _run(args: Any) -> int:
    config = load_config()
    if args.check_config:
        print("configuration ok")
        return 0
    return run_generator(config)


def main(argv: Sequence[str] | None = None) -> int:
    return run_main(argv, "Run the finite Tb2-ext telemetry generator.", _run)


if __name__ == "__main__":
    sys.exit(main())

