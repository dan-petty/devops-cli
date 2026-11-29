# Design

## Decisions
- Number the new merge-gate record `0043` (`docs/adr/0043-required-checks-and-main-ruleset-gate-merges.md`) after the merged `0042` record from `#5235`.
- Place the roadmap and release GitHub App key rules in `SECURITY.md` as rule 18 (`GitHub App Key Placement`) and link to it from ADR 0043 instead of duplicating policy text.
- Record the binding of the three required checks (`Static Analysis`, `Tests & Coverage`, `Semantic PR title`) to the GitHub Actions app as approved owner decision 3 of 2026-11-12, while accurately reflecting the live `main` ruleset (`deletion`, `non_fast_forward`, `pull_request`, `code_scanning`, `code_quality`, `required_status_checks`, `code_coverage`) with `strict_required_status_checks_policy: false` and `bypass_actors: []`.
- Defer replacement of `devops gh branch-protection` to open issue `#7756`.

## Rejected alternatives
- **Keeping ADR 0004 and ADR 0014 separate with additional Status History lines**: rejected because ADR 0004 already has two amendments and contradicts live workflows, exceeding `docs/adr/README.md` amendment limits.
- **Amending ADR 0012 or building the ruleset audit in this PR**: rejected because ADR 0012 is already superseded and `#7756` tracks the code change separately.
