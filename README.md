# tcd-oran-tb2-ext
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21267114.svg)](https://doi.org/10.5281/zenodo.21267114)

`tcd-oran-tb2-ext` is a public research repository for Tb2-ext: an extended, reproducible, software-only RAN telemetry testbed scaffold intended for research and education on pragmatic orchestration between Docker Compose and Kubernetes.

## Software availability

The initial repository skeleton is archived on Zenodo as version `v0.1-repository-skeleton`.

- Version DOI: `10.5281/zenodo.21267114`

For reproducibility, academic references to the archived `v0.1-repository-skeleton` state should use that DOI. Changes made on `main` after the tag are not part of the archived Zenodo record unless a later release and archive are created.

## Relation to Tb1, Tb2 and Tb2-ext

- `Tb1` refers to a Synthetic Controller Testbed built from the `ai_nn_controller` work.
- `Tb2` refers to a Software RAN Telemetry Testbed drawing on `ai_nn_controller` and `CONVERGE-summer-school`.
- `Tb2-ext` is the author’s extension of Tb2 towards reproducible deployment, Compose and Kubernetes workflows, GitOps-ready layout, and multi-group educational use.

Tb2-ext extends Tb2 rather than replacing it. This repository does not change the RF/OTA status of Tb2 and does not claim to implement a full O-RAN RIC/xApp integration testbed, SDR or COTS UE testbed, conformance-grade validation, or production-grade telecom deployment.

## Repository Scope

The current scope is a structured implementation artefact for:

- reproducible repository layout;
- lightweight Docker Compose baseline deployment;
- Kubernetes-oriented starter manifests;
- GitOps-ready desired-state examples;
- multi-instance and multi-group teaching workflows;
- validation scripts and conservative CI scaffolding.

## Implemented Now

The repository currently includes:

- Markdown documentation under [`docs/`](docs);
- a functional three-service Compose baseline in [`compose.yaml`](compose.yaml);
- placeholder Kubernetes files and a legacy placeholder Compose descriptor;
- starter Argo CD and Flux manifests under [`gitops/`](gitops);
- Bash scripts for deployment, checks and cleanup under [`scripts/`](scripts);
- validation scripts under [`tests/`](tests);
- a deterministic Python telemetry-to-decision reference flow under [`tb2_ext/`](tb2_ext);
- GitHub community and workflow scaffolding under [`.github/`](.github);
- lab and example templates under [`labs/`](labs) and [`examples/`](examples).

## Templates and Placeholders

The following are starter artefacts and must be adapted before any substantive Tb2 integration:

- [`compose/docker-compose.tb2-ext.yml`](compose/docker-compose.tb2-ext.yml) is
  a legacy placeholder only; it is not the functional Compose baseline;
- [`k8s/base/`](k8s/base) and [`k8s/overlays/`](k8s/overlays) contain educational starter manifests;
- [`gitops/argocd/`](gitops/argocd) and [`gitops/flux/`](gitops/flux) are GitOps templates with placeholder repository ownership and source references;
- lab and report templates are intended for guided teaching and documentation exercises.

## Repository Structure

- root-level `compose.yaml` and `.env.example` define the functional Compose
  baseline; `compose/` retains the legacy placeholder scaffold;
- `k8s/` contains base Kubernetes manifests and educational overlays;
- `gitops/` contains starter Argo CD and Flux templates that require separate controller installation;
- `docs/` contains architecture, installation, usage, testing and limitation statements;
- `scripts/` contains helper scripts for placeholder deployment, checks and cleanup;
- `tests/` contains repository validation scripts;
- `tb2_ext/` contains the executable, non-controlling Python reference flow;
- `labs/` and `examples/` contain teaching and reporting material.

## Quick Start: Compose Mode

1. Review prerequisites in [`docs/installation.md`](docs/installation.md).
2. Copy the functional example environment and create the ignored result
   directory:

```bash
cp .env.example .env
mkdir -p artifacts
```

3. Validate and build the three images:

```bash
docker compose config
docker compose build
```

4. Start the servers, then run the finite generator:

```bash
docker compose up -d result-collector controller
docker compose run --rm --no-deps telemetry-generator
```

5. Inspect the result and remove the Compose resources when finished:

```bash
python3 -m json.tool artifacts/experiment-result.json
docker compose down --remove-orphans
```

See [`docs/usage.md`](docs/usage.md) for logs, readiness inspection, non-root
artifact permissions, and the complete VM validation sequence.

## Quick Start: Kubernetes Local Mode

1. Ensure `kubectl` and `kustomize` are available.
2. Optionally create or select a local cluster such as `kind` or `minikube`.
3. Deploy the local overlay:

```bash
bash scripts/deploy-k8s-local.sh
```

4. Check the resulting namespace and placeholder deployment:

```bash
bash scripts/check-health.sh
```

5. Clean up with confirmation:

```bash
bash scripts/cleanup.sh
```

## GitOps Note

This repository stores intended desired state in Git and includes starter layouts for Argo CD and Flux. Bootstrap and controller installation are out of scope for the current repository state.

## Educational Use Note

Tb2-ext is designed to support repeated student-group deployment, comparison and reporting. The `group-template`, `group-01` and `group-10` overlays illustrate that teaching model rather than a production tenancy model.

## Limitations

- no real RF/OTA path is implemented here;
- no SDR or COTS UE baseline is implemented here;
- no full O-RAN RIC/xApp integration is implemented here;
- no conformance-grade testing is implemented here;
- no production-grade security, resilience or telecom operations claim is made;
- Kubernetes and GitOps assets are starter templates unless explicitly validated in a target environment;
- validation scripts check repository consistency and selected descriptors only, not end-to-end RAN telemetry correctness.

See [`docs/limitations.md`](docs/limitations.md) for the explicit boundary statement.

## Python Reference Flow

Run one deterministic synthetic telemetry sample through validation, normalization and the safe dry-run controller:

```bash
python3 -m tb2_ext --mode dry-run-control --sequence 2
```

The command prints structured JSON. All modes (`observe`, `advisory` and `dry-run-control`) are non-executing; no real RAN control interface is present. See [`docs/usage.md`](docs/usage.md) for the output shape and rule.

## Citation

Citation metadata is provided in [`CITATION.cff`](CITATION.cff).

Suggested citation basis for the archived repository state:

- software title: `tcd-oran-tb2-ext: Extended Software RAN Telemetry Testbed Skeleton`
- version: `v0.1-repository-skeleton`
- DOI: `10.5281/zenodo.21267114`
- repository URL: `https://github.com/okhoshaba/tcd-oran-tb2-ext`
