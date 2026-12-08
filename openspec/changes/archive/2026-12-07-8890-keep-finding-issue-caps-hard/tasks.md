# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/roadmap/test_finding_issues.py`, `tests/roadmap/test_roadmap_limit_classes.py`, and `tests/config/test_roadmap_job_limit_settings.py` verifying no bonus on old completed issues, env override for `roadmap.finding_issues.issue_limit`, setting ceilings (`> 4 * default` refused), and limit classes
  - Verification: `$ uv run pytest tests/roadmap/test_finding_issues.py tests/roadmap/test_roadmap_limit_classes.py tests/config/test_roadmap_job_limit_settings.py`
- [x] 1.2 Move `RUN_CAP`, `WEEKLY_CAP`, and `MAX_FINDINGS` from `constants.py` to `defaults.py` + `settings.py` (`roadmap.finding_issues`) and remove the bonus in `finding_issues.py`
  - Verification: `$ uv run pytest tests/roadmap/test_finding_issues.py tests/roadmap/test_roadmap_limit_classes.py tests/config/test_roadmap_job_limit_settings.py`

## 2. Documents

- [x] 2.1 Regenerate configuration docs (`docs/CONFIGURATION.md`, `docs/ENV_VARS.md`) and pass `devops docs check` and `openspec validate --all --strict`
  - Verification: `$ uv run devops docs check && npm exec --offline -- openspec validate --all --strict`
