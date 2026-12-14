# job-counter-panels Specification

## Purpose

How a dashboard panel that counts the Job series of a counter reads each series once: a series that starts inside the range counts its last value, and an older series counts its growth, so the panel overcounts no short Job run and loses no first count.

## Requirements

### Requirement: A Job count panel counts a short Job series once
Each query of a dashboard panel that counts `devops_cli_command_total` or `devops_cli_roadmap_stage_total` SHALL read a series with no sample before the range with `last_over_time()` and a series with a sample before the range with `increase()`, so a series with the samples 0 and 1 counts as 1.

#### Scenario: A series with the samples 0 and 1 counts once
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs the case of a Job count panel over a series with the samples 0 and 1 in the range and no sample before it
- **THEN** the panel counts 1 for that series

#### Scenario: A series with a sample before the range keeps its increase
- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs the case of a Job count panel over a series that holds a sample before the range
- **THEN** the panel counts the value of `increase()` for that series

### Requirement: Each Job count panel query holds the form
The query of `Traffic: calls of each command in the range` A, `Commands: calls, errors and latency in the range` A, B and C, `Plans per Day` A, B and C, `Outcomes: plan PRs per day by repository` A, B and C, and `Outcomes: tokens per plan PR` A SHALL read a series with `last_over_time()` when it holds no sample before the range and with `increase()` when it holds one.

#### Scenario: The census finds no query with an unguarded increase
- **WHEN** `uv run python -c "import glob, json, re, sys; p = re.compile(r'increase\(devops_cli_(command_total|roadmap_stage_total)\{'); w = lambda ps: [t for pn in ps for t in (pn.get('targets') or []) + w(pn.get('panels') or [])]; rows = [t['expr'] for f in glob.glob('k8s/devops/dashboards/*.json') for t in w(json.load(open(f))['panels']) if p.search(t.get('expr', ''))]; bad = [e for e in rows if 'unless last_over_time(' not in e]; print(len(rows), len(bad)); sys.exit(0 if rows and not bad else 1)"` runs
- **THEN** it prints `11 0` and exits 0
