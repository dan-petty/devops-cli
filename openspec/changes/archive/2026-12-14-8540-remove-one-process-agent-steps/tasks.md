# Tasks: Remove One-Process Agent Steps (#8540)

- [x] Remove `RunPhase.ALL` and one-process confirmed paths in `implement`, `fix-checks`, and `fix-conflict`
- [x] Reject `--phase all` and confirmed in-runner runs without `--phase` with exit 2
- [x] Delete `apply_implement`, implement `_runs`, and `fix_checks_phases.repair_round`; keep `fix_checks_phases._runs`, `job_repair`, and `fix_conflict` plan path
- [x] Update `SECURITY.md`, ADR 0061 Status History, `docs/roadmap/implement.md`, help strings, living specs, and generated docs
- [x] Update test support and add CLI tests for exit 2 on missing `--phase` in runner and `--phase all`
