# Design: Remove One-Process Agent Steps (#8540)

## Architecture

- `RunPhase` holds only `PREPARE`, `AGENT`, and `PUBLISH`.
- All three agent-step commands (`implement`, `fix-checks`, `fix-conflict`) default `--phase` to `None`.
  - Passing `--phase all` fails Click/Typer option parsing with exit code 2.
  - Inside a runner (`roadmap.implement.in_runner=true`), `--confirm` with no `--phase` raises `typer.BadParameter` (exit code 2) before starting any phase.
  - Outside a runner, `implement --confirm --item <n>` still submits a runner Job, and plan mode (no `--confirm`) still renders plans.
  - `agent` keeps `deny_environment_reads` + `require_agent_runner`; `prepare` and `publish` keep `deny_environment_reads` + `require_runner`.
- `fix_checks_phases` retains `_runs` and `job_repair`; `config/constants.py` retains `CONST_RUNNER_PHASE_PREPARE`, `CONST_RUNNER_PHASE_AGENT`, and `CONST_ROADMAP_FIX_CHECKS_RUNS_DIR`.
- ADR 0061 records `2026-12-14: Fact out of date: --phase all is removed (#8540).` under `## Status History`.
