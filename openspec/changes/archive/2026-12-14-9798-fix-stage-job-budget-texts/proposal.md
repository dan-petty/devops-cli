# Proposal: Correct four texts that give the stage Job a budget of its own (#9798)

## Why

Four live texts still claim that a stage Job has a GitHub request budget of its own or reference a non-existent `roadmap.stage.github_requests_per_hour` setting. A stage process installs the shared request windows of its installation and reads `service.github_requests_per_hour`.

## What Changes

- Update `roadmap.stage.jobs` description in `src/devops_cli/config/settings.py` and regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.
- Update `openspec/specs/roadmap-stage/job/spec.md` via OpenSpec delta to reference the shared `service.github_requests_per_hour` budget (500) instead of an invented stage budget (1000).
- Update `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` comments, test names, and stage Job limit series from 1000 to 500 (with quiet instances sending 420 requests/hour).
