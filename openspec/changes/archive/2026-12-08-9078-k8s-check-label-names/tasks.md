# Tasks

## 1. Behavior

- [x] 1.1 In `tests/commands/k8s/test_k8s_check.py` add `test_k8s_check_reads_no_series_name_inside_a_label_name`: a dashboard whose `expr` reads `label_roadmap_devops_cli_item` and `annotation_roadmap_devops_cli_branch` and the unsent series `devops_cli_not_sent_total`. The check exits 1, names `devops_cli_not_sent_total`, and names no `devops_cli_item` and no `devops_cli_branch`. It fails on the base
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_check.py -k label_name`
- [x] 1.2 In `src/devops_cli/k8s/check.py` give `SERIES_NAME_PATTERN` the lookbehind `(?<![A-Za-z0-9_:])`
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_check.py`

## 2. Live check

- [x] 2.1 Run the check on a `dan-petty/homelab` checkout (`e4c2954`). It prints `Environment tree passed all checks.` and exits 0
  - Verification: `$ uv run devops k8s check --k8s-dir <homelab>/k8s`
