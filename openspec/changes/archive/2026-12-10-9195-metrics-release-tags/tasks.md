# Tasks

## 1. Bound the git reads of the metrics round

Kind: behavior. Reads: `src/devops_cli/github/metrics.py`. Changes: that file, `tests/github/test_github_metrics.py`, `k8s/devops/configmap.yaml`.

- [x] 1.1 Tests for the kept tags, the one history pass, a tag outside the history, two tags on one commit, a failed read and one tag listing fail first.
  - Verification: `$ uv run pytest tests/github/test_github_metrics.py -q`
- [x] 1.2 The cadence walk, the history pass and the shared tag list; the interval of the row.
  - Verification: `$ uv run devops k8s validate k8s/devops/configmap.yaml`

## 2. Documents

- [x] 2.1 The spec says how many git reads a round makes.
  - Verification: `$ uv run devops docs check`
