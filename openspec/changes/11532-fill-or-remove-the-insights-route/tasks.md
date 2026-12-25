# Tasks

## 1. Delete the route and its reader surface

Kind: other.

- [ ] 1.1 In `src/devops_cli/server/routes/roadmap_api.py`, delete the route `get_repo_insights` with its decorator and body (`:279-299`), the model `InsightsResponse` (`:68-75`), the `InsightSummary` row of the `roadmap_reader` import (`:25`) and the row `"InsightsResponse"` of `__all__` (`:537`). Keep the routes `items`, `item`, `claims`, `budgets` and `runs` as they are.
  Verification: `$ ! git grep -n -E 'InsightsResponse|get_repo_insights|InsightSummary|/insights' -- src/devops_cli/server/routes/roadmap_api.py`
- [ ] 1.2 In `src/devops_cli/server/roadmap_reader.py`, delete the model `InsightSummary` (`:94-101`), the protocol method `RoadmapReader.list_insights` (`:148`), the method `ValkeyReader.list_insights` (`:390-427`), the import `from devops_cli.roadmap.brain_weekly import public_insights_key` (`:31`) and the row `"InsightSummary"` of `__all__` (`:478`). The `json` import stays: `_decode_hash` uses it at `:185`.
  Verification: `$ ! git grep -n -E 'InsightSummary|list_insights|public_insights_key' -- src/devops_cli/server/roadmap_reader.py`
- [ ] 1.3 In `src/devops_cli/roadmap/brain_weekly.py`, delete `public_insights_key` (`:45-51`) and the import `from devops_cli.github.repo_ref import RepoRef` (`:28`), which only `:51` used. Keep `entries_key` and the weekly run unchanged.
  Verification: `$ ! git grep -n -E 'public_insights_key|brain-insight-public' -- src`

## 2. Delete the insights tests and drop the insights parts of the tests that stay

Kind: other.

- [ ] 2.1 Delete `tests/server/test_roadmap_api_insights.py`, the test file of the route and of the writer that the change removes. `tests/module_durations.json` holds no row for that file (`git grep -n test_roadmap_api_insights tests/module_durations.json` prints no line), so no row leaves there.
  Verification: `$ test ! -e tests/server/test_roadmap_api_insights.py`
- [ ] 2.2 In `tests/server/test_roadmap_api.py`, drop the import `InsightSummary` (`:23`), the method `FakeValkeyReader.list_insights` (`:187-189`), the path `/api/v1/roadmap/repos/{owner}/{name}/insights` of `expected_paths` (`:322`) and the path `/api/v1/roadmap/repos/acme/widgets/insights` of the 503 loop (`:343`). In `tests/server/test_server_service.py`, drop the path `/api/v1/roadmap/repos/{owner}/{name}/insights` of `expected_api` (`:525`).
  Verification: `$ uv run pytest -n 4 tests/server/test_roadmap_api.py tests/server/test_server_service.py`
- [ ] 2.3 In `tests/grafana/test_grafana_dashboards.py`, change the assertion at `:545` to require only `("roadmap-pipeline.json", "repo")` in the set of repository variables, because the variable `insight_repo` leaves in task 3.2.
  Verification: `$ uv run pytest -n 4 tests/grafana/test_grafana_dashboards.py`

## 3. Update the OpenAPI snapshot and the roadmap pipeline dashboard

Kind: other.

- [ ] 3.1 In `docs/roadmap/service-api.openapi.json`, delete the path `/api/v1/roadmap/repos/{owner}/{name}/insights` (`:1058`) and the schemas `InsightSummary` (`:218-261`) and `InsightsResponse` (`:262-305`). Do not edit another entry.
  Verification: `$ uv run pytest -n 4 tests/server/test_roadmap_api.py -k openapi_schema`
- [ ] 3.2 In `k8s/devops/dashboards/roadmap-pipeline.json`, delete the panel `Project insights` (id 119, `:2264-2342`) from the collapsed `Project brain` row and delete the variable `insight_repo` (`:2444-2467`). Keep the three other panels of the row (`Brain task runs by result`, `Time since last brain task success`, `Brain audit logs`) and the variable `repo`.
  Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards` (the command prints `Linted 7 dashboard(s), 196 panel(s): 0 error(s), 0 warning(s).`)

## 4. Census of the removed names

Kind: other.

- [ ] 4.1 Run the census of the names that the change removes over `src`, `tests`, `docs` and `k8s`, and remove each remaining match. The census printed 50 lines in 9 files on `origin/main` at `b86365865` (`git grep -c -E 'public_insights_key|InsightSummary|InsightsResponse|list_insights|get_repo_insights|brain-insight-public|insight_repo|/insights|Project insights' origin/main -- src tests docs k8s`): `docs/roadmap/service-api.openapi.json` 9, `k8s/devops/dashboards/roadmap-pipeline.json` 4, `src/devops_cli/roadmap/brain_weekly.py` 2, `src/devops_cli/server/roadmap_reader.py` 8, `src/devops_cli/server/routes/roadmap_api.py` 11, `tests/grafana/test_grafana_dashboards.py` 1, `tests/server/test_roadmap_api.py` 4, `tests/server/test_roadmap_api_insights.py` 10 and `tests/server/test_server_service.py` 1. Every line leaves with task 1, 2 or 3. The census over `openspec/specs` runs after the archive, as the first bullet of Workflow follow-up gives it.
  Verification: `$ ! git grep -n -E 'public_insights_key|InsightSummary|InsightsResponse|list_insights|get_repo_insights|brain-insight-public|insight_repo|/insights|Project insights' -- src tests docs k8s`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11532-fill-or-remove-the-insights-route`. Then run the census of the removed names over `openspec/specs` and stop when it prints a line: `! git grep -n -E 'public_insights_key|InsightSummary|InsightsResponse|list_insights|get_repo_insights|brain-insight-public|insight_repo|/insights|Project insights' -- openspec/specs`. The archive applies the deltas of `project-brain-insights-api`, `roadmap-pipeline-dashboard` and `grafana-dashboard-lint`, so the lines of the removed requirement `Insights API route` and of the changed requirements leave the specs with the archive.
- Pending an agent: after the merge, run the census on `origin/main` and stop when it prints a line: `! git grep -n -E 'public_insights_key|InsightSummary|InsightsResponse|list_insights|get_repo_insights|brain-insight-public|insight_repo|/insights|Project insights' -- src tests docs k8s openspec/specs`. Also run `uv run devops grafana dashboards lint k8s/devops/dashboards`. Post in one comment on #11532 that the census prints no line and that the lint prints `Linted 7 dashboard(s), 196 panel(s): 0 error(s), 0 warning(s).`
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- A projection of brain entries through the read API is not planned: no open item asks for one, and the durable brain entries stay in `roadmap:v1:brain-entries:<owner>/<name>` (ADR 0072).
