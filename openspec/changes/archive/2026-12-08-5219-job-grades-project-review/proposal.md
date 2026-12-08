# Proposal: #5219

## Why
The routine weekly project review (`devops roadmap review run`) previously lacked workflow job grades, CLI tool friction rankings, fix effect evaluations, open owner decisions, and live-vs-default configuration limit & coverage reporting. Issue #5219 integrates these signals into the project review using existing telemetry and listing snapshots with zero extra GitHub issue searches.

## What Changes
- Widen the `devops-signal` schema (`src/devops_cli/roadmap/signal_link.py`) with workflow grade, efficiency, usage error, tool error, and config key fields while keeping `value` optional, adding lenient scanning (`scan_signal_links`) alongside strict schema checks.
- Add an optional `signal` field to `.github/ISSUE_TEMPLATE/feature_request.yml` and `.github/ISSUE_TEMPLATE/bug_report.yml`, and validate candidate signal lines during intake (`NewCandidate.refuse_invalid_signals`).
- Add offline git closing-commit and `packaging.version` release resolution (`closing_commit.py`), 24-hour range binning with `since`/retention bounds and confounder flags (`item_ranges.py`), estimator extensions (`effect.py`), usage key checks, Benjamini-Hochberg FDR adjustment, and stored-compare reuse across local folders or the content store (`effect_rows.py`).
- Add the `self_improvement` section (`Workflow grades and improvements`) to `catalog.yaml` between `agentic_jobs` and `dependencies`, wire dry-run and telemetry collection (`self_improvement.py`, `review.py`, `data.py`), render `dot_interval` Vega-Lite figures and subsections N.1–N.9 (`figures.py`, `page.py`, `review.html.j2`), and document linking items to signals in `docs/SELF_IMPROVEMENT.md`.

## Capabilities
- `roadmap-job-grades`: Widens the `devops-signal` link format with key fields, optional numeric/boolean `value`, and tolerant extraction.
- `roadmap-self-improvement`: Evaluates and renders workflow grades, tool friction, fix effects, open owner decisions, and configuration limits/coverage in `devops roadmap review`.

## Impact
- `src/devops_cli/roadmap/signal_link.py`, `effect.py`, `job_grade_report.py`, `intake/intake.py`, `commands/roadmap_jobs.py`
- `src/devops_cli/roadmap/project_review/` (`catalog.yaml`, `catalog.schema.json`, `catalog.py`, `data.py`, `figures.py`, `git_read.py`, `closing_commit.py`, `signal_links.py`, `item_ranges.py`, `effect_rows.py`, `self_improvement.py`, `page.py`, `review.py`, `narrative.py`, `templates/review.html.j2`)
- `.github/ISSUE_TEMPLATE/{feature_request,bug_report}.yml`, `docs/SELF_IMPROVEMENT.md`

## Feasibility
Verified offline against `signal_link.py`, `effect.py`, `job_grade_report.py`, `catalog.yaml`, and existing `project_review` HTML rebuild pipelines using recorded snapshots and fake Prometheus/Loki/content-store test doubles.

## Existing Tool Considered
Reuses `statsmodels` (`scale='X2'` Poisson/Binomial GLM, `multipletests` `fdr_bh`), `scipy.stats` (`permutation_test`, `bootstrap`), `packaging.version`, `markdown-it-py`, `vl-convert`, `plan_grade_queries`/`build_grade_report`, and the content store client (`get_object_to_file`). Custom code covers only signal schema extension, item range slicing, stored compare reuse, and project review section rendering (~550+ lines with tests).
