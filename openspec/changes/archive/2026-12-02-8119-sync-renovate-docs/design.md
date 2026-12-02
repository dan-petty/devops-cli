# Design: sync SDLC and Renovate spec with infra preset

## Approach
Replace the obsolete schedule and cap wording in `docs/SDLC.md` and `openspec/specs/release-concurrency-and-renovate/spec.md` with exact statements backed by `dan-petty/infra` (`renovate/base.json`) and `.github/renovate.json`.

## Rejected alternatives
- **Restore the old Monday minor schedule and 8-PR cap in `dan-petty/infra`**: Rejected because `dan-petty/infra#318` removed those limits deliberately and `.github/renovate.json` already extends `github>dan-petty/infra//renovate/base` without them (`docs/SDLC.md:350`, `openspec/specs/release-concurrency-and-renovate/spec.md:33`).
