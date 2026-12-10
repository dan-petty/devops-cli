# Tasks

## 1. Give each tag the commits it reaches

Kind: behavior. Reads: `src/devops_cli/github/metrics.py`. Changes: that file and `tests/github/test_github_metrics.py`.

- [x] 1.1 Tests for a side branch merged after a tag and for a tag that `HEAD` does not reach fail first.
  - Verification: `$ uv run pytest tests/github/test_github_metrics.py -q`
- [x] 1.2 `get_item_releases` walks the tags over the parents of the commits.
  - Verification: `$ uv run pytest tests/github -q -n 4`

## 2. Documents

- [x] 2.1 The spec has the scenario, and the documents name the setting of the interval.
  - Verification: `$ uv run devops docs check`
