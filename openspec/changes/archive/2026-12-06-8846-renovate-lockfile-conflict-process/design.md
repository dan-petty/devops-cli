# Design

## Decisions
- Put the step-by-step Renovate `uv.lock` conflict resolution procedure and troubleshooting row in `docs/ROUTINE_TASKS.md`, and keep a concise rule with a link in `docs/SDLC.md` under `Automated Dependency Updates (.github/renovate.json)` so each rule lives in one owning document (`docs/ROUTINE_TASKS.md:57`).
- Classify failures into three concrete categories (missing co-update or prerelease tag, upstream cap against a newer pin or coupled consumer, and transitive tool/library cap) aligned with `openspec/specs/renovate-service/spec.md` and `AGENTS.md`.

## Rejected alternatives
- Duplicate the full multi-step procedure in both `docs/SDLC.md` and `CONTRIBUTING.md`. Rejected because duplicating procedures across documents drifts out of sync (`docs/ROUTINE_TASKS.md:57`).
- Document unimplemented automated `renovate/artifacts` intake workflows in `docs/ROUTINE_TASKS.md` before they exist on `main`. Rejected per `docs/ROUTINE_TASKS.md:57` ("no document states a feature that `main` does not have"); the future automation is tracked separately in #8847.
