# Proposal: #5175

## Why
The project ships multiple releases per day, so a single release version rarely accumulates enough attempts to score in isolation, and no check currently detects whether a release increased workflow failure rates, token usage, or runtime per success. `--since-version` also allows evaluating a new design across a release and its subsequent versions together (#5175).

## What Changes
- Add `scipy==1.18.1` as a direct dependency in `pyproject.toml` (already resolved in `uv.lock`).
- Add `src/devops_cli/roadmap/signal_link.py` defining the shared `<!-- devops-signal {...} -->` parser, formatter, `devops-job-grade` marker mapping (`kind="job_grade"`), and `SignallinkError`.
- Add `src/devops_cli/roadmap/effect.py` implementing before/after effect verdicts (`worse`, `too few`, `check the measure`, `held`, `fell`, `not shown`) with `scipy.stats.permutation_test`, `scipy.stats.bootstrap`, statsmodels `GLM(..., scale="X2")`, guard margin checks, and hourly bad-event concentration checks.
- Add `src/devops_cli/roadmap/version_compare.py` with paged Loki result-line reads, merge-to-first-line version window splitting (excluding the gap), two-proportion score tests (`test_proportions_2indep`), Mann-Whitney U tests (`mannwhitneyu`) on successful attempts and failure-loaded costs, Benjamini-Hochberg correction (`multipletests(method="fdr_bh")`), and aggregate `--since-version` grading.
- Add `--since-version` option and rendering to `devops roadmap eval grades` (`src/devops_cli/commands/roadmap_eval_grades.py` and `src/devops_cli/roadmap/job_grade_report.py`), regenerate CLI docs, and add the `Deploys` Argo CD sync annotation query (`devops` app) to `k8s/devops/dashboards/roadmap-pipeline.json`.

## Capabilities
- `roadmap-job-grades`

## Impact
- `devops roadmap eval grades --since-version <V>` reports statistically corrected before/after regressions and the aggregate grade since version `V`.
- Downstream modules (`signal_link`, `effect`, `version_compare`) share one validated signal format and statistical API.
- `k8s/devops/dashboards/roadmap-pipeline.json` displays `Deploys` annotations at Argo CD syncs for `devops`.

## Feasibility
Confirmed against the workspace: `statsmodels==0.15.0` and `scipy==1.18.1` are present in `uv.lock` and installed in `.venv`; `k8s/devops/dashboards/roadmap-pipeline.json` and `k8s/devops/dashboards/devops-cli.json` (which holds the reference `Deploys` annotation query) exist; and `src/devops_cli/k8s/logql.py` provides `execute_loki_query` over `/loki/api/v1/query_range`.

## Existing Tool Considered
In-use tool: `statsmodels` (`https://github.com/statsmodels/statsmodels`, BSD-3-Clause) and `SciPy` (`1.18.1`, BSD-3-Clause). They supply `test_proportions_2indep`, `multipletests`, `GLM`, `mannwhitneyu`, `permutation_test`, and `bootstrap`; custom normal or percentile approximations were rejected. No internal code is deleted.
