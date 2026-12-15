# Tasks: #9689 Remove Dead Brain Paths

- [x] Write failing-first tests covering deleted tracker/comment, decision points, undurable gauge, signals task, and zero `XADD` writes.
- [x] Delete `brain_merge.py`, `brain_quality.py`, cuts files, registry/table rows, constants, defaults, and messages/help references.
- [x] Remove tracker issue paths, undurable gauge/primer, no-op upkeep helpers, signals task, and `brain-events` `XADD` writes.
- [x] Remove `BrainUndurable` alert, promtool case, dashboard panel/variable reference, and update docs and skills.
- [x] Regenerate `docs/TELEMETRY.md` and `docs/commands/roadmap.md`, verify greps print nothing, and pass all test suites and validators.
