# Limitations

This repository has explicit boundaries. They apply to the current scaffold and
to the v0.1.1 executable Docker Compose baseline defined in the architecture
documentation.

## Current Architectural Limits

- The canonical root-level `compose.yaml` runs the three-service Python
  reference flow; it does not represent a full Tb2 runtime.
- `compose/docker-compose.tb2-ext.yml` still contains placeholder Alpine
  services only and is retained as a legacy scaffold, not as a functional
  service topology.
- The functional code path is the local Python reference package under
  `tb2_ext`.
- The Python reference flow processes synthetic telemetry, validates supported
  fields, normalizes values, and emits advisory or dry-run JSON decisions.
- Python unit tests cover the synthetic reference flow, while repository
  validation scripts cover documentation and selected descriptors.
- Existing Kubernetes manifests, overlays, GitOps files, labs, and examples are
  educational starter templates unless separately validated in a target
  environment.
- Namespace overlays illustrate educational separation only; they are not a
  validated multi-tenant or multi-cluster guarantee.
- The current Compose topology has application readiness endpoints but no
  Compose healthcheck declarations or condition-based dependency wiring.
- Health checks in the legacy scripts report scaffold status only. They do not
  prove end-to-end telemetry correctness.

## v0.1.1 Compose Baseline Limits

- The selected baseline is a three-service Compose experiment:
  `telemetry-generator`, `controller`, and `result-collector`.
- The telemetry receiver role is integrated into `controller`; there is no
  separate adapter service for v0.1.1.
- The baseline uses HTTP JSON on the Docker Compose bridge network.
- The generator is finite and deterministic. It is not a continuous traffic or
  network emulator.
- The controller uses the existing Python reference concepts: PRB utilization,
  active UE load, RSRP normalization, safe modes, advisory output, and dry-run
  proposed control.
- Optional throughput, latency, and packet-loss fields may be recorded by
  wrappers, but they are not controller decision inputs for v0.1.1.
- The collector owns the final result artifact. The baseline does not include a
  database, message broker, object store, dashboard, or metrics stack.
- Retry, timeout, duplicate handling, and readiness behavior are intentionally
  minimal and deterministic rather than production-grade.

## Security and Safety Boundaries

- The repository does not implement real RF or OTA operation.
- The repository does not implement an SDR or COTS UE baseline.
- The repository does not control real radio equipment.
- The repository does not perform real O-RAN RIC, xApp, E2, or near-RT control.
- Controller outputs are advisory or dry-run only.
- `executed` must remain `false` for v0.1.1 controller decisions.
- Synthetic action names such as `set-synthetic-load-target` do not correspond
  to a real radio command.
- The baseline operates on synthetic or fixture-based telemetry.
- The baseline must not claim production-grade networking, security,
  resilience, telecom operations, or fault tolerance.
- The repository does not provide conformance-grade O-RAN testing.

## Rejected v0.1.1 Alternatives

- A separate telemetry adapter service was rejected because the current Python
  reference flow already validates, normalizes, and decides in one coherent
  boundary. Splitting it now would add process complexity without a distinct
  responsibility.
- One container per Python module was rejected because visual symmetry is not a
  service boundary.
- File polling through shared volumes was rejected because readiness, partial
  writes, ordering, and duplicate semantics are weaker than HTTP for this
  baseline.
- UDP was rejected because deterministic delivery and error reporting would
  require additional protocol work.
- MQTT, NATS, Kafka, Redis, and AMQP were rejected because an external broker is
  unnecessary for the minimum functional Compose experiment.
- gRPC was rejected because v0.1.1 does not need code generation or extra
  runtime dependencies.
- Kubernetes, GitOps controllers, FlexRIC, E2, SDR, RF/OTA, and physical UE
  dependencies are rejected for the v0.1.1 Compose baseline.

## Deferred Functionality

The following work is explicitly deferred to later milestones or issues:

- final Compose healthcheck declarations, condition-based dependency wiring,
  and complete deterministic startup supervision for `HLT-01`;
- integration-test harness for the full Compose experiment for `TST-01`;
- a new report schema or advanced aggregation beyond the approved result
  contract for `RPT-01`;
- GitHub Actions validation of the executable Compose baseline for `CI-01`;
- final user-facing setup and troubleshooting documentation for `DOC-01`;
- Kubernetes runtime integration;
- GitOps controller bootstrap;
- observability dashboards and metrics backends;
- real RIC, E2, SDR, RF/OTA, UE, or production telecom integration.

These limits should remain explicit in documentation, teaching materials, and
any associated academic reporting.
