# Tasks

## 1. The command counter starts at zero in a cluster pod

- [ ] 1.1 Write the failing tests in `tests/telemetry/test_telemetry_instruments.py`, after `test_prime_counter_rejects_non_counter_instrument` (line 1033). Each test sets `KUBERNETES_SERVICE_HOST` with `monkeypatch.setenv` or removes it with `monkeypatch.delenv(..., raising=False)`, because a CI runner can run in a pod: `test_count_command_in_a_cluster_pod_writes_a_zero_sample_first` sets `KUBERNETES_SERVICE_HOST`, calls `_count_command("roadmap", "ok")`, and asserts that the points of `devops_cli_command_total` hold the value 0 for `command="roadmap", status="ok"` before the value 1; `test_count_command_writes_a_zero_sample_for_each_used_label_set` sets it, counts `roadmap`/`ok`, then `roadmap`/`error`, and asserts four points, one value 0 before one value 1 for each label set; `test_count_command_outside_a_cluster_pod_writes_no_zero_sample` removes `KUBERNETES_SERVICE_HOST`, counts `roadmap`/`ok` and asserts one point of the value 1, as decision 1 of design.md writes them.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py -k count_command`

- [ ] 1.2 Add `_count_command` to `src/devops_cli/main.py` beside `_log_failed_command`, import `runs_in_cluster` from `devops_cli.core.caller` at module level, and replace the four `emit(COMMAND_TOTAL, 1.0, {...})` calls at `main.py:273-280`, `:301`, `:314-318` and `:341` with `_count_command(command_name, status)`, as decision 1 of design.md writes them.
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py -k count_command`

- [ ] 1.3 Prove that the command count still reaches the tracer on a workstation and in a cluster pod: the tests of the command counter and of the failed-command record pass.
  Verification: `$ uv run pytest -n 4 tests/telemetry tests/commands`

## 2. Each Job count query counts a short Job series once

- [ ] 2.1 Add the two failing cases to `tests/fixtures/dashboard_queries/devops-cli.yaml` and `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml`, as decision 3 of design.md writes them: the group `a Job pod counts one command inside the range from a zero sample` with the series `devops_cli_command_total{job="roadmap-stage", command="roadmap", status="ok"}` and `values: "_x183 0 1"` at `interval: 15m`, whose case of `Traffic: calls of each command in the range` A expects `{command="roadmap"} 1`; and the group `a stage Job counts one plan inside the range from a zero sample` with the series `devops_cli_roadmap_stage_total{job="roadmap-stage", repo="dan-petty/devops-cli", result="staged", reason="none"}` and `values: "_x45 0 1"` at `interval: 1h`, whose case of `Plans per Day` A expects `{repo="dan-petty/devops-cli"} 1`. Each case holds the new expression of its target, so the run fails until task 2.2 changes the panel.
  Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py -k "devops-cli or roadmap-pipeline"`

- [ ] 2.2 Change the 11 target expressions of decision 2 of design.md in `k8s/devops/dashboards/devops-cli.json` (`Traffic: calls of each command in the range` A, `Commands: calls, errors and latency in the range` A, B and C), `k8s/devops/dashboards/roadmap-pipeline.json` (`Plans per Day` A, B and C) and `k8s/devops/dashboards/roadmap-service-telemetry.json` (`Outcomes: plan PRs per day by repository` A, B and C and `Outcomes: tokens per plan PR` A), and give the 7 case entries of those panels in `tests/fixtures/dashboard_queries/devops-cli.yaml` (4), `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` (1) and `tests/fixtures/dashboard_queries/roadmap-service-telemetry.yaml` (2) the same expression; the expected samples of those 7 cases stay as they are.
  Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py`

- [ ] 2.3 Check the census of the Job count queries: 11 target expressions of the 3 dashboards read `devops_cli_command_total` or `devops_cli_roadmap_stage_total` through `increase()`, and none of them holds an `increase()` without the `unless last_over_time(` guard.
  Verification: `$ uv run python -c "import glob, json, re, sys; p = re.compile(r'increase\(devops_cli_(command_total|roadmap_stage_total)\{'); w = lambda ps: [t for pn in ps for t in (pn.get('targets') or []) + w(pn.get('panels') or [])]; rows = [t['expr'] for f in glob.glob('k8s/devops/dashboards/*.json') for t in w(json.load(open(f))['panels']) if p.search(t.get('expr', ''))]; bad = [e for e in rows if 'unless last_over_time(' not in e]; print(len(rows), len(bad)); sys.exit(0 if rows and not bad else 1)"`

## 3. The telemetry page names the zero sample

- [ ] 3.1 Add one sentence to the prose of `src/devops_cli/docs/generator.py:1371-1380`, after the created-timestamp zero sample: a devops process in a cluster pod writes a zero sample of each label set of `devops_cli_command_total` before its first count, because a command counts at the end of its process and that count is the first point of its stream, and a command on a workstation keeps its one point, as decision 4 of design.md writes it; then regenerate the page.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 4. The whole change passes the checks of the repository

- [ ] 4.1 Run the lint target of the repository and the tests of the packages that the change touches.
  Verification: `$ make lint`
  Verification: `$ uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py tests/prometheus/test_dashboard_queries.py tests/grafana/test_grafana_dashboards.py`

## Workflow follow-up

- Pending a person: merge the pull request and its release, so that the image with the fix reaches the cluster and the Job pods write the zero sample (SECURITY.md Agent Steps leaves the release steps with a person).
- Pending an agent: at least 2 days after the release and before the end of the Prometheus retention window, run `uv run devops prometheus query 'count((count_over_time(devops_cli_command_total{job="roadmap-stage"}[2d]) == 1) unless count_over_time(devops_cli_command_total{job="roadmap-stage"}[2d] offset 2d))' --time <t>` and the same query with `job="devops-cli-rag-ingest"`, then `uv run devops prometheus query 'count((increase(devops_cli_command_total{job="roadmap-stage"}[2d]) < 0.95 * last_over_time(devops_cli_command_total{job="roadmap-stage"}[2d])) unless count_over_time(devops_cli_command_total{job="roadmap-stage"}[2d] offset 2d))' --time <t>` and the same query with `job="devops-cli-rag-ingest"`, then `uv run devops prometheus query '(last_over_time(devops_cli_roadmap_stage_total{job="roadmap-stage"}[7d]) unless last_over_time(devops_cli_roadmap_stage_total{job="roadmap-stage"}[7d] offset 7d)) or increase(devops_cli_roadmap_stage_total{job="roadmap-stage"}[7d])' --time <t>`, and post in one comment on #6425 each query with its value before the fix (172.9 and 245 for `sum(increase(...))` and `sum(last_over_time(...))` of `devops_cli_command_total`, 303.1 and 176 for `devops_cli_roadmap_stage_total`, measured on 2026-12-04 05:00 UTC) and its value after the fix with the date of the run: each of the four count queries prints 0, and each of the 121 series with 2 samples shows 1 in place of the 1.5 that `increase()` gives it.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
