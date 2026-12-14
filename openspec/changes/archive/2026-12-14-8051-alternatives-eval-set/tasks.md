# Tasks

## 1. Alternatives eval set and CLI subcommand

- [x] 1.1 Add `src/devops_cli/roadmap/evals/alternatives/8002-cpu-quota.yaml` expecting `in-use` with `loky`.
- [x] 1.2 Add `src/devops_cli/roadmap/alternatives_eval.py` using `pydantic-evals` (`Dataset`, `Case`, `EqualsExpected`) over `plan_alternatives`.
- [x] 1.3 Add `src/devops_cli/commands/roadmap_eval_alternatives.py`, register it in `src/devops_cli/commands/roadmap_eval.py`, and add help strings in `src/devops_cli/lang/en/help.py`.

## 2. Tests, generated docs, and archive

- [x] 2.1 Add offline tests in `tests/roadmap/test_roadmap_alternatives_eval.py` covering `8002-cpu-quota`, pre-rule `none` failure, `covers`->`in-use` `loky` pass, wrong tool failure, and `--dry-run`.
- [x] 2.2 Regenerate `docs/commands/roadmap.md`, verify `devops docs check`, and archive this change.
