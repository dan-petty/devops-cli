# Design

## Decisions

- Keep `devops openspec regenerate`. It runs `openspec update --force` under the isolated profile, so a wider global profile cannot add the archive and sync skills.
- Keep the version guard of `regenerate` and move it to `openspec/skills.py`, its one caller's module. It stops a write, and it fails no check.

## Rejected alternatives

- Keep the version check in the gate. Its one purpose was to keep the advice to regenerate correct (`openspec/gate.py`, module text of the base), and that advice goes.
- Delete `devops openspec regenerate`. It blocks no update, and `openspec update` has no project profile (ADR 0010, `isolated_openspec`).
- Regenerate the skills in a Renovate upgrade task. Renovate runs no upgrade task until #6020, and the owner decision removes the manual step now.
