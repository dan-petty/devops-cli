# Tasks

## 1. Behavior

- [ ] 1.1 Write the failing tests in `tests/ai/spend/test_openrouter_reconcile.py`, as decision 1 of `design.md` writes them. Change the expected query of `test_gateway_spend_reads_prometheus_at_next_utc_midnight` (line 68-98) to the 361-character text of decision 1 and keep the assertions of the time `2026-11-18T00:00:00Z` and of the 2 values, so the test fails on the base tree, which sends the old query. Add `test_the_low_spend_day_of_2026_12_11_passes` and `test_the_shortfall_of_2026_12_11_still_fails` beside the tests of `2026-12-10`: each feeds the 2 Activity rows of `2026-12-11` through `_reconcile_day` with the token counts and the `usage` of the issue, the first with the gateway spend `{FLASH: "0.1283", DATED: "0.8419"}` and the exit status 0 and `gateway_within_band` true for `deepseek/deepseek-v4.1-flash-1017` in the JSON that `_reconcile_day` returns, and the second with `{FLASH: "0.1283", DATED: "0.7768"}` and the exit status 1 and `gateway_within_band` false for that model. `_reconcile_day` runs the command with `--format json`, so it cannot show the `[GATEWAY OUT OF BAND]` text. The existing text-mode test (`tests/ai/spend/test_openrouter_reconcile.py:776-806`) already covers that marker.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py`
- [ ] 1.2 Replace the string of `OPENROUTER_PROMQL_QUERY` at `src/devops_cli/ai/spend/openrouter_reconcile.py:22-24` with the 6-string literal of decision 1 of `design.md`, which joins to the query that adds `min_over_time(M[1d]) unless last_over_time(M[1d] offset 1d)` and the `or ... * 0` arm to `sum by (model) (increase(M[1d]))`. Change nothing else in the module, in `src/devops_cli/commands/ai_cost.py` or in the band constants.
  - Verification: `$ uv run pytest -n 4 tests/ai/spend/test_openrouter_reconcile.py`
- [ ] 1.3 Check that the shipped query parses in the Prometheus version of the cluster, 3.17.0: write the value of the constant to a recording rule and check it with `promtool`.
  - Verification: `$ uv run python -c "import yaml; from devops_cli.ai.spend.openrouter_reconcile import OPENROUTER_PROMQL_QUERY as q; open('/tmp/probe-9548.yaml','w').write(yaml.safe_dump({'groups': [{'name': 'probe', 'rules': [{'record': 'probe:openrouter_spend', 'expr': q}]}]}))" && promtool check rules /tmp/probe-9548.yaml`

## 2. The whole change passes the checks of the repository

- [ ] 2.1 Run the lint target of the repository and the tests of the package that the change touches.
  - Verification: `$ make lint`
  - Verification: `$ uv run pytest -n 4 tests/ai/spend`

## Workflow follow-up

- Pending a person: merge the pull request and its release, so that the image with the new query reaches the CronJob `openrouter-reconcile` (SECURITY.md Agent Steps leaves the release steps with a person).
- Pending an agent: after the release that contains the fix, and before Prometheus drops the samples of 2026-12-11, run `uv run devops ai spend reconcile-openrouter --day 2026-12-11` and post one comment on #9548 with its exit status and the line of `deepseek/deepseek-v4.1-flash-1017`; the check passes when the command exits 0 and that line holds `gateway=$0.8419 USD` with no `[GATEWAY OUT OF BAND]`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
