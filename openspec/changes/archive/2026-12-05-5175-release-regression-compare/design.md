# Design

## Decisions
- Use `statsmodels.stats.proportion.test_proportions_2indep(..., method="score")` with minimum `MIN_ATTEMPTS` (`30`) on both windows for success-ratio drop detection (`p < 0.05` and after ratio < before ratio), and `statsmodels.stats.multitest.multipletests(method="fdr_bh")` across comparisons.
- Use `scipy.stats.mannwhitneyu` (one-sided / alternative `"greater"`) with at least 10 successful attempts per side for per-success token and seconds comparisons, evaluating both raw successful attempts and total resource cost per success (allocating failed attempts' tokens and seconds into each window's per-success cost).
- Implement `signal_link.py` using `MarkdownIt("commonmark").disable("inline")` (`html_block` tokens, matching `split_record` in `src/devops_cli/roadmap/stores/store.py:1016`), enforcing max 20 lines, known fields (`kind`, `value`, `job`, `item`, `version`, `at`, `source`), numeric (non-bool) or bool `value`, reading `devops-job-grade` comments as `kind="job_grade"`, and raising `SignallinkError` on violations.
- Implement `effect.py` with fixed RNG seeds for `scipy.stats.permutation_test` and `scipy.stats.bootstrap`, statsmodels `GLM` (`fit(scale="X2")`) for rate comparison against a control, guard margin checks (`>= margin`), and hourly bad-event concentration checks (`> 0.25` in one hour -> `not shown`).
- Page Loki `/loki/api/v1/query_range` in `version_compare.py` using `execute_loki_query`, stepping `end` backwards past the oldest seen timestamp until a page returns fewer entries than `limit`.
- Copy the `Deploys` annotation query from `k8s/devops/dashboards/devops-cli.json:5` into `k8s/devops/dashboards/roadmap-pipeline.json:2` scoped to `name="devops"`.

## Rejected alternatives
- Custom z-test / normal approximation: Rejected because `statsmodels==0.15.0` and `scipy==1.18.1` (`pyproject.toml:73`, `uv.lock`) already provide maintained implementations of score tests, Mann-Whitney U, permutation tests, bootstrap, GLMs, and Benjamini-Hochberg.
- `ruptures` change-point library: Rejected for this item (`#5175`) because change-point segmentation does not answer two-window before/after version comparison; remains deferred unless per-version tests prove noisy.
- Grafana `POST /api/annotations`: Rejected because CLI pods do not hold `DEVOPS_CLI_GRAFANA_TOKEN`; querying `argocd_app_sync_total` in the dashboard requires no write credential (`k8s/devops/dashboards/devops-cli.json:15`).
