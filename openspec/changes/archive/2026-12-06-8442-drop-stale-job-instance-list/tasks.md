# Tasks

## 1. Telemetry Docs Rule

- [x] 1.1 Add failing test in `tests/docs/test_docs.py` checking `DocGenerator.generate_telemetry_docs()` states the instance-id rule and `k8s/devops/` manifest location without `Both CronJob templates`, `cronjob`, or `devops-cli-job`.
  - Verification: `$ uv run pytest -n 0 -q tests/docs/test_docs.py -k stale_job_list` fails on base
- [x] 1.2 Update `src/devops_cli/docs/generator.py` and regenerate `docs/TELEMETRY.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run pytest -n 0 -q tests/docs/test_docs.py`

## 2. Grep and Lint

- [x] 2.1 Verify `! git grep -n "Both CronJob templates" -- docs src`, archive OpenSpec change, and pass `make lint`.
  - Verification: `$ ! git grep -n "Both CronJob templates" -- docs src && uv run devops openspec validate --all --strict && make lint`
