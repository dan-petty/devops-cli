# Proposal: Remove One-Process Agent Steps (#8540)

## Why

`devops roadmap implement`, `devops roadmap step fix-checks`, and `devops roadmap step fix-conflict` previously accepted `--phase all` as a default, running `prepare`, `agent`, and `publish` in one process that held the GitHub App private key. ADR 0061 isolates agent containers from GitHub credentials, and every runner Job already pins `--phase prepare|agent|publish`.

## What Changes

- Remove `RunPhase.ALL` from `src/devops_cli/roadmap/phases/names.py`.
- Remove the `--phase all` default from `implement`, `fix-checks`, `fix-conflict`, and `review`. In a runner, `--confirm` without `--phase` exits 2 with a parser usage error; `--phase all` exits 2 listing `prepare`, `agent`, and `publish`.
- Delete `apply_implement`, `implement_round`, and implement `_runs` from `implement_phases.py`, delete `repair_round` from `fix_checks_phases.py` (keeping `_runs` and `job_repair`), and remove the confirmed one-process branch of `fix_conflict_phases.repair_round` (keeping the plan path).
- Update `SECURITY.md`, `docs/roadmap/implement.md`, `docs/adr/0061-agent-containers-hold-no-github-credential.md` (`## Status History`), CLI help text, generated CLI docs, living specs, and tests.
