# Usage

## Python Reference Flow

From the repository root, run:

```bash
python3 -m tb2_ext --mode dry-run-control --sequence 2
```

Sequence `2` deterministically produces a high-load sample. The reference rule classifies a sample as `high-load` when downlink PRB utilization is at least `0.80` and there are at least `20` active UEs. The output includes validated input, normalized ratios, mode, decision, rationale and sequence identifier:

The telemetry model requires `cell_id` (non-empty string), `sequence_id` (non-negative integer), a timezone-aware ISO 8601 `timestamp`, `dl_prb_utilization_pct` (`0`–`100`), `active_ues` (`0`–`1024`) and `mean_rsrp_dbm` (`-140`–`-40`). Normalization maps utilization to `0`–`1`, active UEs against an illustrative 100-UE reference, and RSRP quality from `-120`–`-70` dBm onto `0`–`1` with clipping.

```json
{
  "decision": {
    "action": {
      "parameters": {
        "target_dl_prb_utilization": 0.7
      },
      "target": "tb2-ext-cell-001",
      "type": "set-synthetic-load-target"
    },
    "executed": false,
    "execution_status": "not-executed",
    "kind": "proposed-control",
    "state": "high-load"
  },
  "input_telemetry": {
    "active_ues": 24,
    "cell_id": "tb2-ext-cell-001",
    "dl_prb_utilization_pct": 83.0,
    "mean_rsrp_dbm": -99.0,
    "sequence_id": 2,
    "timestamp": "2026-01-01T00:00:02Z"
  },
  "mode": "dry-run-control",
  "normalized_values": {
    "active_ue_load": 0.24,
    "dl_prb_utilization": 0.83,
    "mean_rsrp_quality": 0.42
  },
  "rationale": "Dry-run proposal derived from high-load state: utilization 0.83 (meets 0.80) and active UEs 24 (meets 20). The synthetic proposal is explicitly not executed and no RAN control interface exists.",
  "sequence_id": 2
}
```

Available safe modes are `observe`, `advisory` and `dry-run-control`. None can execute a real command. Change `--sequence` to generate another deterministic sample.

## Runnable Service Images

IMG-01 provides runnable images for the architecture-approved services:

- `telemetry-generator`: finite one-shot synthetic telemetry sender.
- `controller`: HTTP server on container port `8080`.
- `result-collector`: HTTP server on container port `8081`.

The repository uses one multi-target Dockerfile so each image copies the same
minimal `tb2_ext` Python package and starts a distinct service entry point:

```bash
docker build --target telemetry-generator -t tb2-ext-telemetry-generator:0.1.1 .
docker build --target controller -t tb2-ext-controller:0.1.1 .
docker build --target result-collector -t tb2-ext-result-collector:0.1.1 .
```

Each image uses Python `3.12-slim`, unbuffered output, a deterministic `/app`
working directory, and a non-root `tb2ext` runtime user.

### Configuration

| Variable | Services | Required | Default |
| --- | --- | --- | --- |
| `TB2_EXT_EXPERIMENT_ID` | all | yes | none |
| `TB2_EXT_SEED` | generator, collector | no | `0` |
| `TB2_EXT_SAMPLE_COUNT` | generator, collector | yes | none |
| `TB2_EXT_START_SEQUENCE` | generator | no | `0` |
| `TB2_EXT_CONTROLLER_MODE` | controller | yes | none |
| `TB2_EXT_CONTROLLER_URL` | generator | yes | none |
| `TB2_EXT_COLLECTOR_URL` | controller | yes | none |
| `TB2_EXT_RESULT_PATH` | collector | yes | none |
| `TB2_EXT_HTTP_TIMEOUT_SECONDS` | generator, controller, collector | no | `2.0` |
| `TB2_EXT_MAX_RETRIES` | generator, controller, collector | no | `3` |
| `TB2_EXT_BIND_HOST` | controller, collector | no | `0.0.0.0` |
| `TB2_EXT_CONTROLLER_PORT` | controller | no | `8080` |
| `TB2_EXT_COLLECTOR_PORT` | collector | no | `8081` |

Smoke-test the image entry points without starting the full Compose topology:

```bash
docker run --rm tb2-ext-controller:0.1.1 --version

docker run --rm \
  -e TB2_EXT_EXPERIMENT_ID=tb2-ext-v011-local-0001 \
  -e TB2_EXT_CONTROLLER_MODE=dry-run-control \
  -e TB2_EXT_COLLECTOR_URL=http://result-collector:8081 \
  tb2-ext-controller:0.1.1 --check-config

docker run --rm \
  -e TB2_EXT_EXPERIMENT_ID=tb2-ext-v011-local-0001 \
  -e TB2_EXT_SAMPLE_COUNT=1 \
  -e TB2_EXT_RESULT_PATH=/tmp/tb2-ext-result.json \
  tb2-ext-result-collector:0.1.1 --check-config

docker run --rm \
  -e TB2_EXT_EXPERIMENT_ID=tb2-ext-v011-local-0001 \
  -e TB2_EXT_SAMPLE_COUNT=1 \
  -e TB2_EXT_CONTROLLER_URL=http://controller:8080 \
  tb2-ext-telemetry-generator:0.1.1 --check-config
```

The `controller` exposes `GET /healthz`, `GET /readyz`, and
`POST /v1/telemetry`. The `result-collector` exposes `GET /healthz`,
`GET /readyz`, and `POST /v1/results`, and persists the deterministic result
artifact at `TB2_EXT_RESULT_PATH`.

These images are runnable independently and are wired into the root-level
`compose.yaml`. Final condition-based health orchestration and the automated
integration harness remain separate follow-on work.

## Compose Mode

The canonical v0.1.1 Compose baseline is the repository-root `compose.yaml`.
It builds and runs `telemetry-generator`, `controller`, and `result-collector`
on a project-scoped bridge network. Inter-service requests use the Compose DNS
names `controller` and `result-collector`; no external broker is required.

The controller and collector ports are published only on host loopback for
manual readiness inspection. The collector writes
`/artifacts/experiment-result.json` through a bind mount to the ignored host
path `artifacts/experiment-result.json`.

If either service port is changed, update the corresponding Compose-DNS URL in
the same uncommitted `.env` (`TB2_EXT_CONTROLLER_URL` or
`TB2_EXT_COLLECTOR_URL`). Keep `TB2_EXT_RESULT_PATH` below `/artifacts` so the
result remains on the host bind mount.

From the repository root, create local configuration and the result directory:

```bash
cp .env.example .env
mkdir -p artifacts
```

The collector defaults to UID/GID `1000:1000` so it remains non-root while
writing the bind mount. If the repository owner has different IDs, change
`TB2_EXT_RUNTIME_UID` and `TB2_EXT_RUNTIME_GID` only in the uncommitted `.env`
to the values reported by `id -u` and `id -g`.

Validate the resolved Compose model before starting containers:

```bash
docker compose config
```

Build all three explicit `0.1.1-dev` images from their existing Dockerfile
targets:

```bash
docker compose build
```

Start the collector and controller first:

```bash
docker compose up -d result-collector controller
docker compose ps
```

For manual VM validation, their current readiness endpoints are available on
loopback at the default ports:

```bash
curl --fail --silent --show-error http://127.0.0.1:8081/readyz
curl --fail --silent --show-error http://127.0.0.1:8080/readyz
```

Run the finite deterministic generator after both servers report ready. Its
stdout is streamed to the terminal and its exit status reports whether all
samples were accepted:

```bash
docker compose run --rm --no-deps telemetry-generator
```

View the long-running service logs:

```bash
docker compose logs --tail=100 result-collector controller
```

Inspect the persisted result:

```bash
python3 -m json.tool artifacts/experiment-result.json
```

With the example defaults, the artifact has experiment ID
`tb2-ext-v011-compose-0001`, seed `0`, three records beginning at sequence `0`,
controller mode `dry-run-control`, and `status` equal to `succeeded` after a
successful run.

Stop the services and remove their containers and project network. The result
artifact remains on the host for inspection:

```bash
docker compose down --remove-orphans
```

`compose/docker-compose.tb2-ext.yml` is a legacy Alpine placeholder descriptor.
The older Compose helper scripts still point to it and must not be used as the
functional three-service flow.

The current topology uses process-order `depends_on` entries only. Final
Compose healthcheck declarations, condition-based dependency wiring, and
complete deterministic startup supervision are deferred to HLT-01. Automated
end-to-end execution is deferred to TST-01, advanced reporting to RPT-01,
Compose execution in GitHub Actions to CI-01, and polished release/user
documentation to DOC-01.

## Kubernetes Local Mode

Kubernetes mode is the local cluster path for overlay-based deployment of the educational scaffold.

1. Ensure `kubectl` and `kustomize` are available and that the current kube-context points at a suitable local cluster.
2. Run `bash scripts/deploy-k8s-local.sh`.
3. Check namespace objects with `kubectl get all -n tb2-ext-local`.

## Group Template Use

[`k8s/overlays/group-template/`](../k8s/overlays/group-template) provides a starter overlay for new student groups. Copy or adapt it when adding a new namespace and naming convention.

## Group Examples

- `group-01` shows an example small-group naming pattern.
- `group-10` shows how the same base can scale to a larger cohort model.

These are examples for educational repetition, not a full multi-tenant operations design.

## GitOps Use

Argo CD and Flux files in this repository are starter templates only. They require separately installed and configured controllers and should be treated as optional follow-on exercises rather than part of the default quick start.

## Cleanup

Use `docker compose down --remove-orphans` for the functional Compose baseline.
The legacy `scripts/cleanup.sh` operates on the placeholder Compose descriptor
and the local Kubernetes namespace, not on root-level `compose.yaml`.
