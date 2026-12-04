# Design

## Decisions
- Remove check-run, base-check, required-check, and mergeability fields/functions from `src/devops_cli/release/merge_candidate.py` so `merge_candidate` evaluates only pull request state, non-draft flag, author, `release-please--branches--main` branch/repo origin, `autorelease: pending` vs `hold-release` labels, semver release title, and `RELEASE_FILES` compare diff.
- Update `.github/workflows/release-merge.yml` to remove `checks: read` and add `--auto` to `gh pr merge "$NUMBER" --repo "$REPOSITORY" --auto --squash --match-head-commit "$HEAD_SHA"`.
- Enforce in `tests/invariants/test_workflow_contracts.py` that `Static Analysis`, `Tests & Coverage` (`.github/workflows/ci.yml`), and `Semantic PR title` (`.github/workflows/pr-checks.yml`) run on `pull_request` for `main` without any `if` condition that can skip on pull requests (including `release-please--*` branches).
- Supersede ADR 0013 with `docs/adr/0050-release-please-drafts-and-auto-merges-releases.md`, preserving `amended-by: ["0040"]` on ADR 0013, restating live ADR 0012/0013/0040 release rules concisely within the ADR token budget, updating `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment counts, and updating live citations in `.github/workflows/publish.yml`, `src/devops_cli/roadmap/resolve.py`, and `RELEASE_CYCLE.md`.

## Rejected alternatives
- Keep `pull_checks` / `mergeable_state` guards in `merge_candidate.py`: duplicates branch ruleset enforcement and rejects running checks before `--auto` can arm.
- Amend ADR 0013 in place: prohibited by `docs/adr/README.md` once facts contradict code and `Considered Options` is absent.
