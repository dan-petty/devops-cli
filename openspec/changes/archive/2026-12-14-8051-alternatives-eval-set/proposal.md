# Proposal

## Why

The alternatives check (`devops roadmap alternatives`) has no evaluation set and no `devops roadmap eval alternatives` subcommand. The `#8002` CPU-quota need (where `loky` is already in `pyproject.toml` and maps `covers` to `in-use`) cannot be verified in a repeatable evaluation set.

## What Changes

- Add `src/devops_cli/roadmap/evals/alternatives/8002-cpu-quota.yaml` holding the `#8002` cgroup CPU-quota case expecting `verdict: in-use` and `tool: loky`.
- Add `src/devops_cli/roadmap/alternatives_eval.py` loading YAML cases into a `pydantic-evals` `Dataset` with `EqualsExpected()`, running each case through `plan_alternatives` against a read-only checkout store (`pyproject.toml` PURLs and `docs/adr/`), and rendering per-case pass/fail reports.
- Add `devops roadmap eval alternatives` (`src/devops_cli/commands/roadmap_eval_alternatives.py`, registered in `src/devops_cli/commands/roadmap_eval.py`) with `--source`, `--cases-dir`, and `--dry-run`, exiting 0 on pass and 1 on failure.
- Add offline tests in `tests/roadmap/test_roadmap_alternatives_eval.py` doubling model, web search, and deps.dev edges, and regenerate `docs/commands/roadmap.md`.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives`: add requirements for the packaged alternatives evaluation set (`8002-cpu-quota`), the `devops roadmap eval alternatives` subcommand, and pass/fail scoring on expected verdict and tool.

## Impact

- Code & data: `src/devops_cli/roadmap/evals/alternatives/8002-cpu-quota.yaml`, `src/devops_cli/roadmap/alternatives_eval.py`, `src/devops_cli/commands/roadmap_eval_alternatives.py`, `src/devops_cli/commands/roadmap_eval.py`, `src/devops_cli/lang/en/help.py`.
- Tests & docs: `tests/roadmap/test_roadmap_alternatives_eval.py`, regenerated `docs/commands/roadmap.md`.

## Existing Tool Considered

Uses `pydantic-evals` (already in `pyproject.toml`) for `Dataset`, `Case`, `EqualsExpected`, and `EvaluationReport`, wrapping the project's existing `plan_alternatives` logic with a minimal checkout store and CLI entrypoint.
