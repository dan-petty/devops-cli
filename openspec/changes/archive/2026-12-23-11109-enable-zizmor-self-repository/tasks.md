# Tasks

## 1. Behavior

- [x] 1.1 Re-enable `self-repository` in `.github/zizmor.yml` and convert all 30 `uses: ./.github/` references across 15 workflows to `uses: $/.github/`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files && uv run pre-commit run actionlint --hook-stage manual --all-files`
- [x] 1.2 Update `tests/roadmap/test_roadmap_runner_tools.py` to match `$/.github/actions/devtools-commands`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_runner_tools.py`

## 2. Documents

- [x] 2.1 Record which commit supplies actions for `publish.yml` and `release-image.yml` in `design.md`
  - Verification: `$ uv run devops docs check`
