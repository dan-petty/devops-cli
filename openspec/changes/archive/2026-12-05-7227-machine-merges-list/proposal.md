## Why
`AGENTS.md` and `docs/SDLC.md` cite only Renovate (#6031, #6547) for machine merges and keep outdated minor/patch Renovate text, omitting release pull request auto-merge (`release.yml` / `release-merge.yml`) and onboarding row 11 (`devops repos onboard`, ADR 0035) (#7227).

## What Changes
- Move the single authoritative list of machine merges (Renovate, release pull requests, and `devops repos onboard`) to `#### Machine Merges` in `docs/SDLC.md` and update the Renovate preset rule to include major updates and pins except when `dependencyDashboardApproval` holds.
- Link `AGENTS.md` from `**Only a person**` to `docs/SDLC.md#machine-merges` in place of `#6031` and `#6547`, keeping all person safety exceptions intact under `CONST_AGENTS_MD_MAX_CHARS`.
- Documentation-only change (`skip_specs: true`); fits in one pull request.

## Feasibility
Confirmed against `origin/main`:
- `AGENTS.md` line 21 names only `#6031` and `#6547`.
- `docs/SDLC.md` lines 27, 346, and 357 state only a person merges or hold the old minor/patch Renovate exception.

## Existing Tool Considered
No tool applies because this updates prose in two Markdown files; zero code is built and zero token build cost is incurred.
