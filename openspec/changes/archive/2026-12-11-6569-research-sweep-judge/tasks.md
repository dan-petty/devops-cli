# Tasks: #6569

- [x] 1.1 Write failing TDD tests in `tests/research/test_sweep_judge.py` covering rule-first, second-sweep skip, changed text re-judge, record limit, sweep corpus, citation accept/drop, daily token limit across runs, Valkey cache failure fallback, 30-day TTL, `valkey:threat_intel:research:v1` prefix, judge digest lines, shared candidate limit, and uncached deferred judged `yes` findings.
- [x] 1.2 Add `CONST_VALKEY_RESEARCH_PREFIX` and TTL constants to `src/devops_cli/config/constants.py`, add `JudgeRecordOutcome` tracking in `src/devops_cli/research/judge.py`, and add `SweepCorpus`, `SweepJudgeMemory`, and record builders in `src/devops_cli/research/sweep_judge.py`.
- [x] 1.3 Wire the judge step, shared candidate limit, and judge digest lines into `src/devops_cli/research/models.py`, `src/devops_cli/research/sweep.py`, `src/devops_cli/commands/research.py`, and `src/devops_cli/lang/en/messages.py`.
- [x] 1.4 Add `DEVOPS_CLI_QDRANT_API_KEY` (`secretKeyRef` from Secret `devops-cli`) to `k8s/devops/cronjob-research-sweep.yaml` and update `openspec/specs/research-sweep/spec.md` purpose line.
- [x] 1.5 Run tests, `kubeconform`, `kube-linter`, `ruff`, `mypy --strict`, `devops docs check`, and archive `6569-research-sweep-judge`.
