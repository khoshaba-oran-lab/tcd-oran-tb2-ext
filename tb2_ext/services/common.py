"""Shared service configuration and HTTP helpers."""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib import error, parse, request

SERVICE_VERSION = "0.1.1"


class ConfigError(ValueError):
    """Raised when service configuration is missing or invalid."""


class HttpRequestError(RuntimeError):
    """Raised when an HTTP request cannot be completed."""


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: dict[str, Any]


def read_required_str(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} is required")
    return value


def read_optional_str(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name, default).strip()
    return value or default


def read_int(
    env: Mapping[str, str],
    name: str,
    default: int | None = None,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    raw = env.get(name)
    if raw is None or raw == "":
        if default is None:
            raise ConfigError(f"{name} is required")
        value = default
    else:
        try:
            value = int(raw)
        except ValueError as exc:
            raise ConfigError(f"{name} must be an integer") from exc
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ConfigError(f"{name} must be at most {maximum}")
    return value


def read_float(
    env: Mapping[str, str],
    name: str,
    default: float,
    minimum_exclusive: float | None = None,
) -> float:
    raw = env.get(name)
    if raw is None or raw == "":
        value = default
    else:
        try:
            value = float(raw)
        except ValueError as exc:
            raise ConfigError(f"{name} must be a number") from exc
    if minimum_exclusive is not None and value <= minimum_exclusive:
        raise ConfigError(f"{name} must be greater than {minimum_exclusive:g}")
    return value


def read_base_url(env: Mapping[str, str], name: str) -> str:
    value = read_required_str(env, name).rstrip("/")
    parsed = parse.urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ConfigError(f"{name} must be an http or https URL")
    return value


def build_service_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="validate environment configuration and exit",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print service version and exit",
    )
    return parser


def run_main(
    argv: Sequence[str] | None,
    description: str,
    run: Callable[[argparse.Namespace], int],
) -> int:
    parser = build_service_parser(description)
    args = parser.parse_args(argv)
    if args.version:
        print(SERVICE_VERSION)
        return 0
    try:
        return run(args)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    except HttpRequestError as exc:
        print(f"http error: {exc}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


def request_json(
    method: str,
    url: str,
    payload: Mapping[str, Any] | None,
    timeout_seconds: float,
) -> HttpResponse:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, sort_keys=True).encode("utf-8")
        headers["Content-Type"] = "application/json"
    http_request = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(http_request, timeout=timeout_seconds) as response:
            return HttpResponse(response.status, _decode_json_body(response.read()))
    except error.HTTPError as exc:
        return HttpResponse(exc.code, _decode_json_body(exc.read()))
    except error.URLError as exc:
        raise HttpRequestError(f"{method} {url} failed: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HttpRequestError(f"{method} {url} timed out") from exc


def request_json_with_retries(
    method: str,
    url: str,
    payload: Mapping[str, Any] | None,
    timeout_seconds: float,
    max_retries: int,
) -> HttpResponse:
    attempts = max_retries + 1
    last_error: HttpRequestError | None = None
    for attempt in range(attempts):
        try:
            response = request_json(method, url, payload, timeout_seconds)
        except HttpRequestError as exc:
            last_error = exc
            response = None
        if response is not None and response.status != 503:
            return response
        if attempt + 1 < attempts:
            time.sleep(0.25 * (attempt + 1))
    if response is not None:
        return response
    assert last_error is not None
    raise last_error


def _decode_json_body(raw: bytes) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        decoded = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"schema_version": "tb2-ext.error.v1", "error": "invalid-json-body"}
    return decoded if isinstance(decoded, dict) else {"body": decoded}

