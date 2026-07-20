# Testing and Validation

## Approach

Validation in this repository is intentionally lightweight. The goal is to
confirm the Python reference behavior and that documentation, Compose syntax,
and Kubernetes starter manifests remain coherent.

## Current Checks

- `docker compose config` for the canonical root-level `compose.yaml`, when
  Docker Compose is available
- Docker image builds and smoke tests for the three IMG-01 service images, when
  Docker is available
- `kustomize build` for overlay rendering, when Kustomize is available
- `kubectl` client-side dry-run style validation where a reachable cluster context and compatible command path are available
- script-based health and telemetry checks
- documentation existence checks
- Python unit tests for the synthetic telemetry reference flow

## Scripts

- [`tests/validate-docs.sh`](../tests/validate-docs.sh)
- [`tests/validate-compose.sh`](../tests/validate-compose.sh)
- [`tests/validate-k8s.sh`](../tests/validate-k8s.sh)

`tests/validate-compose.sh` still targets the legacy placeholder descriptor as
part of the older scaffold. For CMP-01, validate the functional topology from
the repository root with:

```bash
docker compose config
```

Run the Python unit tests from the repository root:

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Build the runnable service images:

```bash
docker build --target telemetry-generator -t tb2-ext-telemetry-generator:0.1.1 .
docker build --target controller -t tb2-ext-controller:0.1.1 .
docker build --target result-collector -t tb2-ext-result-collector:0.1.1 .
```

Run lightweight image smoke tests:

```bash
docker run --rm tb2-ext-telemetry-generator:0.1.1 --version
docker run --rm tb2-ext-controller:0.1.1 --version
docker run --rm tb2-ext-result-collector:0.1.1 --version

docker run --rm tb2-ext-controller:0.1.1 --check-config
```

The final command is expected to fail with a clear configuration error because
required environment variables are intentionally omitted. Use the documented
environment variables in `docs/usage.md` for valid `--check-config` runs.

## Expected Outcome

The validation scripts should succeed on a minimally prepared development machine, or degrade gracefully with explicit skip messages when an optional tool or cluster context is missing.

## Limits

These checks do not prove production readiness, telecom correctness, or real
end-to-end RAN telemetry correctness. They validate the synthetic reference
behavior, service entry points, repository scaffold, and selected descriptors
only. Manual Compose execution is performed separately on Ubuntu Server 24.04.
The automated multi-container integration harness is deferred to TST-01, and
GitHub Actions execution of Docker Compose is deferred to CI-01.
