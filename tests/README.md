# Tests

This directory provides lightweight validation for the repository scaffold and Python reference flow.

- `validate-docs.sh` checks key documentation files.
- `validate-compose.sh` validates Compose syntax when Docker Compose is available.
- `validate-k8s.sh` renders Kustomize overlays when Kustomize is available.
- `test_reference_flow.py` exercises telemetry validation, safe controller modes and deterministic output using the Python standard library.

They are intended for local development and conservative CI checks.
