# Tasks

- [x] Update the `kubeconform` hook in `.pre-commit-config.yaml` to use `bash -c` with `set -o pipefail` and a 0-resource guard.
- [x] Prove failure on a missing render directory and on empty stdin, and pass on `uv run pre-commit run kubeconform --hook-stage manual --all-files`.
- [x] Archive the OpenSpec change creating `kubeconform-hook`.
