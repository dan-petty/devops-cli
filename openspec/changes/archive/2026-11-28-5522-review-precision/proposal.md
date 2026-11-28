# Proposal: #5522

## Why

The roadmap pipeline split (#5482) needs a measured offline precision with 95% Wilson confidence interval across decided review findings (`VERIFIED` + `MITIGATED` over decided verdicts, excluding `UNVERIFIED`), surfaced alongside `devops review stats`. Live 30-PR shadow collection and owner verdicts belong to #6275.

## What Changes

- Add `src/devops_cli/review/precision.py` with `ReviewPrecision` and `review_precision(findings)` calling `statsmodels.stats.proportion.proportion_confint(..., alpha=0.05, method="wilson")`.
- Extend `devops review stats` in `src/devops_cli/commands/review.py` to print the `review_precision n=... precision=... ci_low=... ci_high=...` summary line.

## Capabilities

### New Capabilities

- `review-precision`: Offline precision and 95% Wilson score interval calculation and `devops review stats` output line.

### Modified Capabilities

None.

## Impact

- Code: `src/devops_cli/review/precision.py` (new), `src/devops_cli/commands/review.py`, `src/devops_cli/review/__init__.py`
- Tests: `tests/review/test_review_precision.py`

## Feasibility

`statsmodels` (`proportion_confint(..., method="wilson")`) is already installed and used in `src/devops_cli/roadmap/job_grade.py`. `devops review stats` already loads deduplicated `history.counted` findings in `src/devops_cli/commands/review.py`.

## Existing Tool Considered

Uses `statsmodels` (`statsmodels.stats.proportion.proportion_confint`, verdict `in-use`) for the Wilson score interval; builds only the thin finding-status counting wrapper (~2,000 tokens, <1 hour vs 100,000-200,000 tokens for the separate #6275 live run).
