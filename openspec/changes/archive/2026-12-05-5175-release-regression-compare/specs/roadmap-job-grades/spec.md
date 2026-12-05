## ADDED Requirements

### Requirement: Release compare version window and paged result-line read
`version_compare` SHALL split attempts into an after window from the first result line of version `V` to `now` (capped at 7 days) and a before window covering the 7 days before `V`'s first merge, excluding the gap between merge and first line, and the result-line reader SHALL read all pages from Loki `/loki/api/v1/query_range`.

#### Scenario: Window bounds exclude gap and out-of-window lines
- **WHEN** a fixture places result lines inside the after window, inside the before window, in the gap between merge and first result line, and outside both windows
- **THEN** the compare window helper returns only the attempts inside the before and after windows

#### Scenario: Paged reader collects all pages
- **WHEN** a fake Loki endpoint returns two pages of result lines
- **THEN** the reader returns the result lines from both pages

### Requirement: Release compare statistical signals and multiple-comparison control
The version compare SHALL run `statsmodels.stats.proportion.test_proportions_2indep(..., method="score")` (minimum `MIN_ATTEMPTS` per side, `p < 0.05`, ratio fell) for success, SHALL run `scipy.stats.mannwhitneyu` on successful attempts' tokens and seconds (minimum 10 successes per side, `p < 0.05`, median rose) plus failure-loaded per-success cost, and SHALL apply Benjamini-Hochberg FDR control across comparisons before emitting a verdict.

#### Scenario: Success ratio drop signals only when significant
- **WHEN** 40 attempts at 0.90 before are compared with 30 attempts at 0.60 after, and separately with 30 attempts at 0.85 after
- **THEN** a success regression signal is emitted for 0.60 and none is emitted for 0.85

#### Scenario: Doubled success medians or doubled failed-attempt cost signals efficiency change
- **WHEN** one fixture doubles successful median tokens from 1.0M to 2.0M (`n >= 10` per side), and another doubles failed-attempt cost while keeping equal success medians
- **THEN** both fixtures return an efficiency signal

#### Scenario: Benjamini-Hochberg suppresses 1 of 20 at p=0.04
- **WHEN** 1 comparison has `p = 0.04` and 19 comparisons have `p = 0.90`
- **THEN** Benjamini-Hochberg adjustment suppresses any verdict

### Requirement: Aggregate `--since-version` grade and minimum attempt guard
`devops roadmap eval grades --since-version <V>` SHALL print `too few` with no p-value when attempts fall below `MIN_ATTEMPTS`, and SHALL report one aggregate grade across version `V` and later versions from the first line of `V` to `now` (capped at 7 days).

#### Scenario: Below minimum prints too few without p-value
- **WHEN** a fixture has 25 before attempts and 15 after attempts
- **THEN** `--since-version` output contains `too few` and no p-value

#### Scenario: Aggregate grade across V and later versions
- **WHEN** 30 attempts occur from the first line of `V` across `V` and three newer versions each under 10 attempts
- **THEN** `--since-version V` reports 30 attempts and one aggregate grade

### Requirement: Shared `devops-signal` comment link format
`signal_link` SHALL parse and format `<!-- devops-signal {...} -->` HTML comment blocks with at most 20 lines and known fields (`kind`, `value`, `job`, `item`, `version`, `at`, `source`) where `value` is a number or boolean only, raising `SignallinkError` otherwise, and SHALL read `devops-job-grade` markers as `kind="job_grade"`.

#### Scenario: Signal link round-trip, job-grade mapping, and strict validation
- **WHEN** valid links round-trip through format and parse, a `devops-job-grade` marker is parsed, and inputs with a string `value`, unknown field, or 21 lines are parsed
- **THEN** valid links round-trip identically, the marker yields `kind="job_grade"`, and invalid inputs raise `SignallinkError`

### Requirement: Intervention effect estimators and guard checks
`effect` SHALL evaluate before/after outcomes across item units, returning `too few` under `MIN_ATTEMPTS`, `check the measure` at 30/30 after successes, `worse` for significant drops (0.90 to 0.60 across 40 units), `held` or `not shown` for guard margins, `fell` for control-adjusted target drops (60 to 6), and `not shown` when one hour holds more than 25% of bad events.

#### Scenario: Effect verdicts cover drops, guards, controls, and hourly clusters
- **WHEN** tested across each effect fixture (too few, 30/30 all-success, 0.90->0.60 drop, guard margins, 60->6 target drop with flat control, and >25% hourly outlier)
- **THEN** each fixture returns its exact expected verdict

### Requirement: SciPy dependency and `roadmap-pipeline` Deploy annotations
`pyproject.toml` SHALL declare `scipy` directly alongside `statsmodels`, and `k8s/devops/dashboards/roadmap-pipeline.json` SHALL include the `Deploys` annotation query scoped to the `devops` Argo CD application.

#### Scenario: Direct SciPy dependency and dashboard lint pass
- **WHEN** `uv tree --depth 1` and Grafana dashboard linting run
- **THEN** `scipy` appears as a direct dependency and `roadmap-pipeline.json` lints cleanly with its `Deploys` annotation query
