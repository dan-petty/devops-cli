# Design

## Decisions

1. **Count `VERIFIED` and `MITIGATED` as correct and exclude `UNVERIFIED`:** Matches `CONTEXT.md` and `category_metrics.py`; `n = verified + mitigated + invalidated`. When `n == 0`, return `precision=None` and `interval=None` without calling `proportion_confint`.
2. **Use `statsmodels.stats.proportion.proportion_confint(..., method="wilson", alpha=0.05)`:** Reuses the maintained `statsmodels` dependency already used by `job_grade.py`. Importing `proportion_confint` at module level inside `precision.py` and importing `precision` lazily inside `review_stats` keeps CLI startup imports clean while allowing direct spy patching.
3. **Append `review_precision` output line to `devops review stats`:** Prints `review_precision n=<n> precision=<p:.3f> ci_low=<low:.3f> ci_high=<high:.3f>` (or `precision=none ci_low=none ci_high=none` when `n == 0`) so operators and eval scripts parse one line without creating a new command.

## Rejected alternatives

- **Re-implement the Wilson score formula inline:** Unnecessary duplication of maintained `statsmodels` code.
- **Create a new `devops review eval` subcommand:** Splits accuracy stats across two commands when `devops review stats` already aggregates session findings.
