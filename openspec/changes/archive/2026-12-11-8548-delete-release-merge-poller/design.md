## Context

With `dan-petty/github-workflows` `v0.12.0`, the push-triggered `release.yml` workflow enables GitHub auto-merge on release pull requests and leaves auto-merge off whenever `hold-release` is present. `Tests on Main` runs `devops_cli.release.release_files` from the base commit to verify only `RELEASE_FILES` change.

## Decisions

- Consolidate `RELEASE_FILES`, `release_file_refusals`, and minimal compare helpers directly in `src/devops_cli/release/release_files.py`, eliminating `merge_candidate.py` and `.github/workflows/release-merge.yml`.
- Supersede ADR 0050 with ADR 0067 rather than editing ADR 0050's frozen body, retaining all still-active rules and the exact governance wording required by `owner_steps.py`.
- Deliver both `#8548` and `#8343` in one pull request (ADR 0058) because both revise the same `RELEASE_CYCLE.md` sections.
