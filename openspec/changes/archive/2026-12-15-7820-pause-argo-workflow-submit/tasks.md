## 1. Implementation

- [x] 1.1 Check `is_service_poll_paused()` in `src/devops_cli/roadmap/stage/stage_submit.py` (`run_stage_round` and `_submit`).
- [x] 1.2 Check `is_service_poll_paused()` in `src/devops_cli/roadmap/alternatives_submit.py` (`run_alternatives_round`).

## 2. Verification

- [x] 2.1 Add pause/resume tests in `tests/roadmap/stage/test_roadmap_stage_submit.py` and `tests/roadmap/test_roadmap_alternatives_pod.py`.
- [x] 2.2 Run `pytest`, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
