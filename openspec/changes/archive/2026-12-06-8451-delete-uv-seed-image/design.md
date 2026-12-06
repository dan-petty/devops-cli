# Design

## Decisions
- Delete `uv-seed-build`, `uv-seed-record`, `uv-seed`, and `/lock/stub` from `Dockerfile` while preserving `/lock/dev.txt` in stage `lock` because stage `service-test` (`.github/workflows/service-image-test.yml`) still installs dev dependencies from `/lock/dev.txt`.
- Remove unused `DEVTOOLS_IMAGE` and `runner-image-ref` inputs alongside `uv-seed-smoke` from `smoke.Dockerfile` and `.github/actions/image-smoke/action.yml` because `uv-seed` was their only consumer.
- Update the Purpose line of `openspec/specs/ci-image-smoke/spec.md` directly and update the requirements of all five affected specs through OpenSpec deltas so `devops openspec check` and `openspec validate --all --strict` pass.

## Rejected alternatives
- **Keep `uv-seed` for a speculative future reader**: rejected because #7072 was closed as not planned after #8071 and keeping `uv-seed` wastes CI and release runner time on every image PR and release.
