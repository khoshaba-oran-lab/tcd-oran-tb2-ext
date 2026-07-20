# Tb2-ext Architecture

## Overview

Tb2-ext extends the Tb2 baseline into a reproducible repository structure for
software-only orchestration experiments. The design goal is educational clarity,
repeatability, and safe execution rather than full telecom feature coverage.

The current executable baseline is the deterministic Python reference flow in
`tb2_ext`. It validates synthetic telemetry, normalizes it, applies an
explainable controller rule, and emits structured JSON. The root-level
`compose.yaml` wires that flow into the functional three-service Compose
topology. The older descriptor under `compose/` remains placeholder-only.

## Current Repository State

The repository currently contains:

- a functional, deterministic Python reference package under `tb2_ext`;
- unit tests for telemetry validation, controller modes, and deterministic
  output under `tests`;
- image entry-point modules under `tb2_ext.services`;
- one multi-target Dockerfile for the `telemetry-generator`, `controller`, and
  `result-collector` service images;
- a functional root-level `compose.yaml` using all three image targets;
- legacy placeholder Docker Compose services in
  `compose/docker-compose.tb2-ext.yml` that are not part of the experiment;
- starter Kubernetes, GitOps, lab, and example files that are documentation or
  teaching templates unless explicitly validated in a target environment;
- GitHub Actions workflows that run lightweight repository validation scripts.

CMP-01 provides the network, deterministic environment wiring, loopback-only
debug ports, process-order dependencies, and bind-mounted result path. Final
health-based orchestration remains deferred to HLT-01.

## Relationship to Baseline Tb2

Tb2-ext sits above the Tb2 software RAN telemetry concept as an orchestration
and packaging extension. The repository does not embed a broader Tb2 runtime,
does not use real RF/OTA inputs, and does not connect to a RIC, E2 node, SDR, or
physical UE. The v0.1.1 baseline remains synthetic and advisory.

## v0.1.1 Compose Architecture Decision

The selected minimum executable service decomposition is:

1. `telemetry-generator`
2. `controller`
3. `result-collector`

The telemetry receiver or adapter role is integrated into `controller` for
v0.1.1. The current Python reference API already couples telemetry validation,
normalization, and controller decision production into a single safe flow. A
separate adapter container would add deployment and retry complexity without a
separate data ownership boundary.

This is the smallest decomposition that still demonstrates a genuine
inter-service telemetry experiment:

- one service produces deterministic telemetry;
- one service receives telemetry and performs validation, normalization, and
  decision logic;
- one service receives and persists final experiment results.

No service is split merely to mirror Python modules.

```text
                         Docker Compose network

  +---------------------+      HTTP JSON       +----------------------+
  | telemetry-generator |  POST /v1/telemetry  |      controller      |
  | finite one-shot     +--------------------->| long-running server  |
  | synthetic samples   |                      | validate/decide      |
  +----------+----------+                      +----------+-----------+
             |                                            |
             | local logs                                  | HTTP JSON
             |                                            | POST /v1/results
             v                                            v
       generator exit                           +----------------------+
                                                |   result-collector   |
                                                | long-running server  |
                                                | validate/persist     |
                                                +----------+-----------+
                                                           |
                                                           v
                                               mounted result artifact
```

## Service Boundaries

| Service | Lifecycle | Responsibility | Inputs | Outputs |
| --- | --- | --- | --- | --- |
| `telemetry-generator` | Finite one-shot | Create a deterministic sequence of synthetic telemetry messages and send each message to `controller`. | Environment variables for experiment ID, seed, sample count, start sequence, timeout, and controller URL. | HTTP telemetry requests, local stdout logs, exit code. |
| `controller` | Long-running | Expose HTTP readiness and telemetry endpoints; validate telemetry; normalize supported fields; call the current `tb2_ext` decision flow; forward accepted decisions to `result-collector`. | HTTP telemetry messages, environment variables for mode, experiment ID, collector URL, retry, and timeout. | HTTP response per telemetry message, HTTP result submissions, local stdout logs, exit code on fatal startup/configuration failure. |
| `result-collector` | Long-running | Expose HTTP readiness and result endpoints; validate controller decisions; deduplicate by deterministic message key; persist the final experiment result. | HTTP experiment result messages, environment variables for expected experiment ID, output path, expected count, retry/timeout policy. | JSON result artifact on a mounted volume, HTTP responses, local stdout logs, exit code on fatal startup/configuration failure. |

The generator is intentionally finite so Compose can run a reproducible
experiment to completion. The controller and collector are servers because they
provide health checks and stable inter-service endpoints.

## Transport Selection

v0.1.1 uses HTTP over the default Docker Compose bridge network with JSON
request and response bodies.

Selected endpoints:

- `GET /healthz` on `controller` and `result-collector`;
- `GET /readyz` on `controller` and `result-collector`;
- `POST /v1/telemetry` on `controller`;
- `POST /v1/results` on `result-collector`.

The IMG-01 service images use container port `8080` for `controller` and
container port `8081` for `result-collector`. Compose uses those ports on the
isolated bridge network and publishes them on host loopback only for manual
debugging and validation.

HTTP is selected because it works reliably in Docker Compose, supports clear
health checks, requires no external broker, can be integration-tested with the
Python standard library, and preserves deterministic behavior when request
ordering and retry limits are explicit.

Rejected alternatives for v0.1.1:

- File polling through shared volumes: simple, but weak readiness semantics and
  ambiguous partial-write behavior.
- `stdin` or shell pipelines: not a realistic inter-service Compose boundary.
- UDP: low overhead, but delivery, ordering, duplicate handling, and error
  responses are weaker than needed for deterministic tests.
- MQTT, NATS, Kafka, Redis, or AMQP: useful later, but introduce an external
  broker and operational surface that is unnecessary for the baseline.
- gRPC: precise contracts, but adds code generation and dependencies that are
  unnecessary for the current Python standard-library implementation target.
- Kubernetes services or ingress: out of scope for the Compose baseline.

## Data Contracts

The versioned JSON contracts are defined in
[`docs/compose-contracts.md`](compose-contracts.md). The required contracts are:

- telemetry input: `tb2-ext.telemetry.v1`;
- controller decision: `tb2-ext.decision.v1`;
- final experiment result: `tb2-ext.experiment-result.v1`;
- health/readiness response: `tb2-ext.health.v1`.

The contracts preserve the fields already supported by the Python reference
flow: PRB utilization, active UE load, RSRP, controller mode, action/no-action
result, recommendation, dry-run safety, and deterministic output. Throughput,
latency, and packet loss are optional telemetry observations for v0.1.1. They
may be accepted and recorded by service wrappers, but the current controller
rule does not use them for decisions.

## Deterministic Experiment Model

Each experiment has a deterministic `experiment_id` and integer `seed`.

Required handling:

- `experiment_id` is supplied by environment variable or mounted configuration;
- `seed` defaults to `0` if omitted and must be recorded in every result;
- generated telemetry uses deterministic `sequence_id` values;
- the same `experiment_id`, `seed`, `sample_count`, `start_sequence`, and
  controller mode must produce the same result artifact;
- message identifiers are derived from deterministic fields:
  `<experiment_id>:<cell_id>:<sequence_id>`;
- timestamps in generated synthetic telemetry use deterministic UTC ISO 8601
  values, matching the current reference pattern.

The current Python function `synthetic_telemetry(sequence_id)` is sufficient for
the first implementation. The `seed` is still included in contracts so later
generators can vary deterministic fixture sets without changing service
interfaces.

## Configuration

v0.1.1 should use environment variables for small scalar settings and mounted
files only for result persistence or optional fixture input.

Expected environment variables:

| Variable | Used by | Meaning |
| --- | --- | --- |
| `TB2_EXT_EXPERIMENT_ID` | all services | Deterministic experiment identifier. |
| `TB2_EXT_SEED` | generator, collector | Integer deterministic seed, default `0`. |
| `TB2_EXT_SAMPLE_COUNT` | generator, collector | Number of telemetry messages expected. |
| `TB2_EXT_START_SEQUENCE` | generator | First sequence ID, default `0`. |
| `TB2_EXT_CONTROLLER_MODE` | controller | One of `observe`, `advisory`, `dry-run-control`. |
| `TB2_EXT_CONTROLLER_URL` | generator | Controller base URL. |
| `TB2_EXT_COLLECTOR_URL` | controller | Collector base URL. |
| `TB2_EXT_RESULT_PATH` | collector | Path for persisted JSON result artifact. |
| `TB2_EXT_HTTP_TIMEOUT_SECONDS` | all services | Per-request timeout configuration. |
| `TB2_EXT_MAX_RETRIES` | all services | Bounded retry count configuration. |
| `TB2_EXT_CONTROLLER_PORT` | controller | Controller listen port, default `8080`. |
| `TB2_EXT_COLLECTOR_PORT` | collector | Collector listen port, default `8081`. |

Secrets are not required for v0.1.1 because the baseline runs only on a local
Compose network with synthetic data.

## Transient and Persistent Data

Transient data:

- in-flight HTTP requests;
- service logs;
- controller validation and decision state for a single request.

Persistent data:

- the result collector's final JSON experiment artifact;
- optional per-message result records if needed by `RPT-01`.

The generator and controller should not persist authoritative experiment state.
The collector owns the final artifact.

## Startup Ordering

The CMP-01 Compose file uses short-form `depends_on` for process start order,
but deliberately has no healthcheck declarations or condition-based dependency
wiring. The documented operator sequence is:

1. `result-collector` starts first and serves `/healthz`;
2. `controller` starts, validates its configuration, checks collector readiness,
   then serves `/readyz`;
3. the operator runs `telemetry-generator`, whose existing entry point checks
   controller readiness before sending telemetry.

`depends_on` alone does not prove application readiness. Final deterministic
startup supervision is HLT-01 work.

## Health and Readiness Semantics

`/healthz` means the service process is alive and able to return JSON.

`/readyz` means the service can perform its assigned role:

- `controller` readiness requires valid configuration and a reachable
  `result-collector` readiness endpoint;
- `result-collector` readiness requires valid configuration and writable result
  output path or directory.

The generator does not need a long-lived health endpoint because it is a finite
one-shot service. Its readiness behavior is the pre-send wait loop for
`controller /readyz`.

## Retry and Timeout Behavior

Retries must be bounded and deterministic:

- every HTTP request uses `TB2_EXT_HTTP_TIMEOUT_SECONDS`;
- transient connection errors and HTTP `503` may be retried up to
  `TB2_EXT_MAX_RETRIES`;
- HTTP `400`, `409`, and schema validation failures are not retried;
- retry delay should be fixed or deterministically derived from attempt number,
  not random;
- if retries are exhausted, the sending service fails with a non-zero exit code.

## Duplicate Message Handling

The deterministic duplicate key is:

```text
<experiment_id>:<cell_id>:<sequence_id>
```

Controller behavior:

- if the same telemetry key is received again with an identical body, return the
  same decision response and do not create a conflicting result;
- if the same key is received with a different body, return HTTP `409`.

Collector behavior:

- if the same result key is received again with an identical body, return HTTP
  `200` or `202` without changing the final result;
- if the same result key is received with a different body, return HTTP `409`
  and mark the experiment failed.

## Invalid Message Handling

Invalid telemetry includes missing fields, malformed types, invalid ranges,
unsupported contract versions, and timestamps without timezone information.

Required behavior:

- receiver returns HTTP `400` with a structured error body;
- the invalid message is not forwarded;
- the experiment is marked failed if the invalid message was part of the
  expected deterministic sequence;
- services log the validation reason without claiming real RAN impact.

The Python `TelemetryValidationError` messages provide the initial validation
source for required fields and supported ranges.

## Failure Propagation

Failures must propagate toward the finite experiment outcome:

- generator failure to reach `controller` after retries exits non-zero;
- controller failure to validate telemetry returns `400`;
- controller failure to forward an accepted decision after retries returns
  `502` and exits non-zero if the failure is fatal to the run;
- collector duplicate conflicts or invalid results return `409` or `400` and
  mark the experiment failed;
- collector write failure returns `500`, reports not ready, and exits non-zero
  if it cannot recover.

No service should silently drop a message that belongs to the expected
experiment sequence.

## Exit-Code Semantics

| Service | Exit code `0` | Non-zero exit |
| --- | --- | --- |
| `telemetry-generator` | All expected telemetry messages were accepted by `controller`. | Configuration error, readiness timeout, validation error response, retry exhaustion, or unexpected response. |
| `controller` | Normal shutdown after Compose stops the experiment. | Fatal configuration error or unrecoverable collector forwarding failure. |
| `result-collector` | Normal shutdown after Compose stops the experiment. | Fatal configuration error, result path write failure, or unrecoverable schema/duplicate conflict. |

The final experiment success is determined by the collector artifact, not by the
controller merely staying alive.

## Shutdown Behavior

Services must handle `SIGTERM` from Docker Compose:

- generator stops sending new messages and exits non-zero if the expected
  sequence is incomplete;
- controller stops accepting new telemetry, allows an in-flight request to
  finish within the configured timeout, then exits;
- collector flushes the result artifact before exit when possible.

No shutdown path performs real RAN control or cleanup.

## Experiment Completion Criteria

An experiment is complete when the collector has persisted an artifact with:

- matching `experiment_id`;
- matching `seed`;
- exactly `TB2_EXT_SAMPLE_COUNT` accepted result records;
- no validation errors, duplicate conflicts, forwarding failures, or write
  failures;
- deterministic summary fields matching the accepted records;
- `status: "succeeded"`.

If any expected message fails, the collector writes or reports
`status: "failed"` with structured error details where possible.

## Docker Compose Mode

Compose mode is the local baseline path for:

- single-host experimentation;
- low-friction reproduction;
- quick validation of service contracts;
- future integration of broader Tb2-derived components.

The root-level `compose.yaml` implements the selected functional reference
topology. It is a synthetic, safe baseline and must not be described as a full
Tb2 or production telecom runtime. The descriptor under `compose/` remains a
legacy placeholder.

## Kubernetes-Oriented Mode

Kubernetes assets remain starter templates for later education and integration
work. They are not part of the v0.1.1 executable Compose baseline and must not
be required for the Compose experiment.

## GitOps-Ready Desired-State Layout

Desired state examples remain available in:

- `k8s/base` for common starter objects;
- `k8s/overlays` for local and group-specific variants;
- `gitops/argocd` for Application/ApplicationSet starters;
- `gitops/flux` for Kustomization starters.

These files do not imply that GitOps bootstrap or production deployment is
complete.

## Multi-Group Model

The namespace and overlay examples illustrate a teaching model. They are not a
validated multi-tenant or multi-cluster design.

## Security and Safety Boundaries

The v0.1.1 baseline:

- does not control real radio equipment;
- does not perform real RIC, E2, SDR, RF/OTA, or physical UE operations;
- produces advisory or dry-run decisions only;
- uses synthetic or fixture-based telemetry;
- must not claim production-grade networking, security, resilience, or fault
  tolerance.

## Implementation Mapping

Implementation is divided across the following issues:

- `IMG-01`: build container images and define service entry points for the
  generator, controller, and collector. The image-level implementation uses a
  shared multi-target Dockerfile and Python modules under `tb2_ext.services`.
- `CMP-01`: replace placeholder Compose services with the selected topology,
  network, environment variables, and result bind mount. The canonical
  root-level topology now provides this mapping.
- `HLT-01`: add final Compose healthcheck declarations, condition-based
  dependency wiring, and complete deterministic startup supervision.
- `TST-01`: add an integration-test harness that runs the finite Compose
  experiment and verifies service interactions.
- `RPT-01`: evolve reporting beyond the existing approved deterministic result
  contract, including any advanced aggregation.
- `CI-01`: add GitHub Actions validation for images, Compose config, health,
  and deterministic experiment output.
- `DOC-01`: update final user-facing setup, usage, and troubleshooting
  documentation after the executable baseline exists.

This architecture does not make the legacy placeholder Compose descriptor,
Kubernetes manifests, CI workflows, or production Tb2/RIC integration
functional.
