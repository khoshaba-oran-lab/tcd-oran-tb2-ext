# Compose Data Contracts

This document defines the v0.1.1 JSON contracts for the executable Docker
Compose baseline. The contracts are intentionally small enough to implement
with the current Python reference code and Python standard-library HTTP
servers.

## Contract Rules

- JSON object bodies are required for all `POST` requests.
- Unknown fields may be ignored by the receiver unless this document says they
  affect duplicate detection or persistence.
- `schema_version` is required on every request and response contract.
- v0.1.1 receivers accept only the exact versions listed here.
- Deterministic message identity is derived from
  `<experiment_id>:<cell_id>:<sequence_id>`.
- Timestamps must be ISO 8601 strings with timezone information.
- Numeric values must be finite JSON numbers.
- Validation failures return HTTP `400`.
- Duplicate deterministic IDs with conflicting bodies return HTTP `409`.

## Telemetry Input Contract

Contract version: `tb2-ext.telemetry.v1`

Producer: `telemetry-generator`

Consumer: `controller`

Endpoint: `POST /v1/telemetry`

### Example

```json
{
  "schema_version": "tb2-ext.telemetry.v1",
  "experiment_id": "tb2-ext-v011-local-0001",
  "seed": 0,
  "cell_id": "tb2-ext-cell-001",
  "sequence_id": 2,
  "timestamp": "2026-01-01T00:00:02Z",
  "dl_prb_utilization_pct": 83.0,
  "active_ues": 24,
  "mean_rsrp_dbm": -99.0,
  "throughput_mbps": 118.5,
  "latency_ms": 21.7,
  "packet_loss_pct": 0.2
}
```

### Fields

| Field | Required | Type | Units | Valid range | Notes |
| --- | --- | --- | --- | --- | --- |
| `schema_version` | yes | string | none | `tb2-ext.telemetry.v1` | Contract selector. |
| `experiment_id` | yes | string | none | non-empty | Stable run identifier. |
| `seed` | yes | integer | none | `0` to `2147483647` | Deterministic generator seed. |
| `cell_id` | yes | string | none | non-empty | Current Python validation strips surrounding whitespace. |
| `sequence_id` | yes | integer | none | `0` or greater | Deterministic sample sequence. |
| `timestamp` | yes | string | UTC recommended | ISO 8601 with timezone | Generated samples should be deterministic. |
| `dl_prb_utilization_pct` | yes | number | percent | `0.0` to `100.0` | Used by the current controller rule. |
| `active_ues` | yes | integer | UE count | `0` to `1024` | Used by the current controller rule and normalized load. |
| `mean_rsrp_dbm` | yes | number | dBm | `-140.0` to `-40.0` | Used for normalized signal quality. |
| `throughput_mbps` | no | number | Mbit/s | `0.0` or greater | Optional observation; not used by the v0.1.1 rule. |
| `latency_ms` | no | number | milliseconds | `0.0` or greater | Optional observation; not used by the v0.1.1 rule. |
| `packet_loss_pct` | no | number | percent | `0.0` to `100.0` | Optional observation; not used by the v0.1.1 rule. |

### Validation and Error Behavior

The controller must reject telemetry when:

- a required field is missing;
- a field has the wrong type;
- a numeric value is outside its valid range;
- `timestamp` is not timezone-aware ISO 8601;
- `schema_version` is unsupported;
- the same deterministic ID is reused with a conflicting body.

On validation failure, the controller returns:

```json
{
  "schema_version": "tb2-ext.error.v1",
  "experiment_id": "tb2-ext-v011-local-0001",
  "message_id": "tb2-ext-v011-local-0001:tb2-ext-cell-001:2",
  "error": "validation-failed",
  "detail": "dl_prb_utilization_pct must be between 0 and 100"
}
```

## Controller Decision Contract

Contract version: `tb2-ext.decision.v1`

Producer: `controller`

Consumers: `telemetry-generator` as an HTTP response and `result-collector` as
part of the final result submission.

Endpoints:

- response body from `POST /v1/telemetry`;
- nested in `POST /v1/results`.

For the v0.1.1 image entry points, `POST /v1/results` uses this decision
object directly as the request body. The collector then validates the decision
and writes the aggregate `tb2-ext.experiment-result.v1` artifact. A separate
result-submission envelope is intentionally not introduced for IMG-01.

### Example

```json
{
  "schema_version": "tb2-ext.decision.v1",
  "experiment_id": "tb2-ext-v011-local-0001",
  "message_id": "tb2-ext-v011-local-0001:tb2-ext-cell-001:2",
  "sequence_id": 2,
  "mode": "dry-run-control",
  "input_telemetry": {
    "cell_id": "tb2-ext-cell-001",
    "sequence_id": 2,
    "timestamp": "2026-01-01T00:00:02Z",
    "dl_prb_utilization_pct": 83.0,
    "active_ues": 24,
    "mean_rsrp_dbm": -99.0
  },
  "normalized_values": {
    "active_ue_load": 0.24,
    "dl_prb_utilization": 0.83,
    "mean_rsrp_quality": 0.42
  },
  "decision": {
    "kind": "proposed-control",
    "state": "high-load",
    "action": {
      "type": "set-synthetic-load-target",
      "target": "tb2-ext-cell-001",
      "parameters": {
        "target_dl_prb_utilization": 0.7
      }
    },
    "executed": false,
    "execution_status": "not-executed"
  },
  "rationale": "Dry-run proposal derived from high-load state: utilization 0.83 (meets 0.80) and active UEs 24 (meets 20). The synthetic proposal is explicitly not executed and no RAN control interface exists."
}
```

### Fields

| Field | Required | Type | Units | Valid range | Notes |
| --- | --- | --- | --- | --- | --- |
| `schema_version` | yes | string | none | `tb2-ext.decision.v1` | Contract selector. |
| `experiment_id` | yes | string | none | non-empty | Must match telemetry input. |
| `message_id` | yes | string | none | deterministic key | `<experiment_id>:<cell_id>:<sequence_id>`. |
| `sequence_id` | yes | integer | none | `0` or greater | Mirrors telemetry input. |
| `mode` | yes | string | none | `observe`, `advisory`, `dry-run-control` | Controller mode. |
| `input_telemetry` | yes | object | mixed | valid telemetry subset | Fields accepted by the current Python reference flow. |
| `normalized_values` | yes | object | ratios | `0.0` to `1.0` | Current keys are `active_ue_load`, `dl_prb_utilization`, and `mean_rsrp_quality`. |
| `decision` | yes | object | mixed | see below | Safe advisory or dry-run output. |
| `rationale` | yes | string | none | non-empty | Human-readable explanation. |

### Decision Object

| Field | Required | Type | Valid values | Notes |
| --- | --- | --- | --- | --- |
| `kind` | yes | string | `observation`, `recommendation`, `proposed-control` | Mirrors current Python modes. |
| `state` | yes | string | `nominal`, `high-load` | Based on PRB utilization and active UEs. |
| `action` | mode-dependent | object or null | see below | `null` for observation and nominal dry-run results. |
| `recommendation` | advisory only | string | `maintain-configuration`, `review-capacity-relief` | Present only for advisory decisions. |
| `executed` | yes | boolean | `false` | Must remain false in v0.1.1. |
| `execution_status` | dry-run only | string | `not-executed` | Required for `dry-run-control`. |

`action`, when present, is advisory only:

| Field | Required | Type | Valid values | Notes |
| --- | --- | --- | --- | --- |
| `type` | yes | string | `set-synthetic-load-target` | Synthetic action type only. |
| `target` | yes | string | non-empty cell ID | No real RAN target is controlled. |
| `parameters.target_dl_prb_utilization` | yes | number | `0.0` to `1.0` | Current reference value is `0.7`. |

### Validation and Error Behavior

The collector must reject a decision when:

- `schema_version` is unsupported;
- `experiment_id` does not match the configured experiment;
- `message_id` does not match the deterministic key;
- `executed` is anything other than `false`;
- a dry-run action claims real execution;
- required normalized values or telemetry fields are missing.

## Final Experiment Result Contract

Contract version: `tb2-ext.experiment-result.v1`

Producer: `result-collector`

Consumer: persisted artifact and integration tests

Artifact path: configured by `TB2_EXT_RESULT_PATH`

### Example

```json
{
  "schema_version": "tb2-ext.experiment-result.v1",
  "experiment_id": "tb2-ext-v011-local-0001",
  "seed": 0,
  "controller_mode": "dry-run-control",
  "status": "succeeded",
  "expected_count": 1,
  "accepted_count": 1,
  "duplicate_count": 0,
  "invalid_count": 0,
  "started_at": "2026-01-01T00:00:00Z",
  "completed_at": "2026-01-01T00:00:02Z",
  "records": [
    {
      "message_id": "tb2-ext-v011-local-0001:tb2-ext-cell-001:2",
      "sequence_id": 2,
      "state": "high-load",
      "decision_kind": "proposed-control",
      "executed": false,
      "action_type": "set-synthetic-load-target",
      "recommendation": null,
      "warning": "dry-run-only"
    }
  ],
  "errors": []
}
```

### Fields

| Field | Required | Type | Units | Valid range | Notes |
| --- | --- | --- | --- | --- | --- |
| `schema_version` | yes | string | none | `tb2-ext.experiment-result.v1` | Contract selector. |
| `experiment_id` | yes | string | none | non-empty | Configured deterministic ID. |
| `seed` | yes | integer | none | `0` to `2147483647` | Generator seed used for the run. |
| `controller_mode` | yes | string | none | `observe`, `advisory`, `dry-run-control` | Mode used for all records. |
| `status` | yes | string | none | `succeeded`, `failed` | Final experiment status. |
| `expected_count` | yes | integer | messages | `0` or greater | Configured sample count. |
| `accepted_count` | yes | integer | messages | `0` to `expected_count` | Unique valid result records. |
| `duplicate_count` | yes | integer | messages | `0` or greater | Identical duplicate submissions. |
| `invalid_count` | yes | integer | messages | `0` or greater | Rejected messages or results. |
| `started_at` | yes | string | UTC recommended | ISO 8601 with timezone | May be deterministic in tests. |
| `completed_at` | yes | string | UTC recommended | ISO 8601 with timezone | May be deterministic in tests. |
| `records` | yes | array | none | length `accepted_count` | Stable order by `sequence_id`. |
| `errors` | yes | array | none | empty on success | Structured failure details. |

### Record Fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `message_id` | yes | string | Deterministic key. |
| `sequence_id` | yes | integer | Original telemetry sequence. |
| `state` | yes | string | `nominal` or `high-load`. |
| `decision_kind` | yes | string | `observation`, `recommendation`, or `proposed-control`. |
| `executed` | yes | boolean | Always `false` for v0.1.1. |
| `action_type` | yes | string or null | Synthetic action type when present. |
| `recommendation` | yes | string or null | Advisory recommendation when present. |
| `warning` | yes | string or null | Use `dry-run-only` when an action is proposed. |

### Error Fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `message_id` | no | string | Present when the error is tied to a message. |
| `error` | yes | string | Stable error class such as `validation-failed`. |
| `detail` | yes | string | Human-readable explanation. |

### Completion and Compatibility

A result is successful only when `accepted_count` equals `expected_count`,
`invalid_count` is `0`, there are no conflicting duplicates, and all records
are dry-run safe. Integration tests should compare deterministic fields and may
ignore wall-clock fields if a later implementation uses real service time.

Minor v1-compatible additions may add optional fields. Removing fields,
changing field types, changing units, or changing valid ranges requires a new
contract version.

## Health and Readiness Contract

Contract version: `tb2-ext.health.v1`

Producers: `controller`, `result-collector`

Consumers: Docker Compose health checks, startup wait logic, integration tests

Endpoints:

- `GET /healthz`
- `GET /readyz`

### Healthy Example

```json
{
  "schema_version": "tb2-ext.health.v1",
  "service": "controller",
  "status": "ok",
  "ready": true,
  "experiment_id": "tb2-ext-v011-local-0001",
  "details": {
    "collector_reachable": true,
    "mode": "dry-run-control"
  }
}
```

### Not Ready Example

```json
{
  "schema_version": "tb2-ext.health.v1",
  "service": "controller",
  "status": "starting",
  "ready": false,
  "experiment_id": "tb2-ext-v011-local-0001",
  "details": {
    "collector_reachable": false
  }
}
```

### Fields

| Field | Required | Type | Notes |
| --- | --- | --- | --- |
| `schema_version` | yes | string | Must be `tb2-ext.health.v1`. |
| `service` | yes | string | `controller` or `result-collector`. |
| `status` | yes | string | `ok`, `starting`, or `error`. |
| `ready` | yes | boolean | `true` only when the service can perform its role. |
| `experiment_id` | yes | string | Configured experiment ID. |
| `details` | yes | object | Service-specific diagnostic fields. |

HTTP status codes:

- `/healthz` returns `200` when the process can answer, otherwise no response or
  `500`;
- `/readyz` returns `200` when `ready` is `true`;
- `/readyz` returns `503` when the process is alive but not ready.
