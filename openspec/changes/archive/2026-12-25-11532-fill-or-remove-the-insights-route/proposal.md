# Proposal

## Why

The roadmap Service route `GET /api/v1/roadmap/repos/{owner}/{name}/insights` reads the Valkey hash `roadmap:v1:brain-insight-public:<owner>/<name>` and always answers with an empty `insights` list (#11532). No code in `src/` writes that hash. The writer that the issue names, `publish_public_insights`, already left the tree with the change of #11313, so the route has no source of data. A reader of the API cannot tell "no insights" from "no job writes them". This change removes the route with the model, the reader method, the key helper, the OpenAPI entries, the Grafana panel that reads it and the tests that stand on it.

## What Changes

- Remove the route `GET /api/v1/roadmap/repos/{owner}/{name}/insights` (`get_repo_insights`) and the model `InsightsResponse` from `src/devops_cli/server/routes/roadmap_api.py` (`:279`, `:68`), with the `InsightSummary` import of that module and the row of `__all__`.
- Remove the model `InsightSummary` (`src/devops_cli/server/roadmap_reader.py:94`), the protocol method `RoadmapReader.list_insights` (`:148`) and the method `ValkeyReader.list_insights` (`:390`), with the import of `public_insights_key` (`:31`) and the row of `__all__` (`:478`).
- Remove `public_insights_key` from `src/devops_cli/roadmap/brain_weekly.py` (`:45`) and the import of `RepoRef` (`:28`), which only that function used (`:51`).
- Remove from `docs/roadmap/service-api.openapi.json` the path `/api/v1/roadmap/repos/{owner}/{name}/insights` and the schemas `InsightSummary` and `InsightsResponse`. The test `tests/server/test_roadmap_api.py` holds the served document against this snapshot.
- Remove from `k8s/devops/dashboards/roadmap-pipeline.json` the `Project insights` Infinity table panel (id 119, `:2264-2342`) and the variable `insight_repo` (`:2455`). The panel is the only consumer of the route: its target URL is `/api/v1/roadmap/repos/${insight_repo}/insights?limit=20` (`:2296`), so it would read a 404 after the route goes. The `Project brain` row keeps its three other panels and the `infinity` datasource stays for `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- Delete `tests/server/test_roadmap_api_insights.py` and remove the insights parts of `tests/server/test_roadmap_api.py` (`:23`, `:187`, `:322`, `:343`), of `tests/server/test_server_service.py` (`:525`) and of `tests/grafana/test_grafana_dashboards.py` (`:545`).
- Spec deltas: `project-brain-insights-api` removes the requirement `Insights API route` and changes the requirement `Roadmap pipeline Project brain row`; `roadmap-pipeline-dashboard` changes the requirement `The repository variables list each managed repository`; `grafana-dashboard-lint` changes the two requirements that give a panel count for the products dashboards.
- A consumer observes the change: the route is gone from the served document, the Service answers 404 on it, and the dashboard panel leaves. The change carries spec deltas.
- Retained: `brain_weekly.entries_key`, the `brain_weekly` weekly run and its durable entries under `roadmap:v1:brain-entries:<owner>/<name>`, the `infinity` datasource and the other routes of the roadmap Service API.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The change removes behavior and adds no requirement.

### Modified Capabilities

- `project-brain-insights-api`: the requirement `Insights API route` describes the removed route and is removed; the requirement `Roadmap pipeline Project brain row` loses the `Project insights` Infinity table that read it.
- `roadmap-pipeline-dashboard`: the requirement `The repository variables list each managed repository` names the variables `repo` and `insight_repo`; it names only `repo` after the change.
- `grafana-dashboard-lint`: the requirement `Each counter panel states its empty case` and the scenario of `The seven dashboards pass every empty-case rule` give counts for the seven dashboards; the counts of `k8s/devops/dashboards/roadmap-pipeline.json` and of the panel total change with the removed panel, and the other counts are set to the values measured in this checkout.

## Impact

- Code: `src/devops_cli/server/routes/roadmap_api.py`, `src/devops_cli/server/roadmap_reader.py`, `src/devops_cli/roadmap/brain_weekly.py`.
- Tests: deleted `tests/server/test_roadmap_api_insights.py`; changed `tests/server/test_roadmap_api.py`, `tests/server/test_server_service.py`, `tests/grafana/test_grafana_dashboards.py`.
- Documents and manifests: `docs/roadmap/service-api.openapi.json` (snapshot of the served OpenAPI document), `k8s/devops/dashboards/roadmap-pipeline.json` (rendered into ConfigMap `grafana-devops-cli-roadmap-pipeline`), and the three spec files above. No new dependency, option, setting or message catalog entry. `uv run devops docs generate` writes none of these files.

## Feasibility

**Premise verdict:** holds

The route and its reader are in the tree of `origin/main` at `b86365865`, and the writer is already gone:

- `git grep -n list_insights origin/main -- src` prints `roadmap_reader.py:148` (protocol), `roadmap_reader.py:390` (method) and `routes/roadmap_api.py:288` (the route). The route is defined in `src/devops_cli/server/routes/roadmap_api.py:279`, not in `src/devops_cli/server/service.py` as the issue states; `create_service_app` mounts the router.
- `git grep -n brain-insight-public origin/main -- src tests docs k8s` prints two lines: `src/devops_cli/roadmap/brain_weekly.py:51` (the key helper) and `tests/server/test_roadmap_api_insights.py:72` (a test assertion). No code writes the key.
- `git grep -n publish_public_insights origin/main -- src tests docs k8s` prints no line: the writer left the tree with the archived change `openspec/changes/archive/2026-12-25-11313-connect-or-remove-settings-with-no`. The premise of the issue holds for that reason; the route is empty because no writer exists, not only because no job calls one.
- `git grep -n insight_repo origin/main -- src tests docs k8s` prints `k8s/devops/dashboards/roadmap-pipeline.json:2296` (the panel URL), `:2455` (the variable) and `tests/grafana/test_grafana_dashboards.py:545` (the test that requires the variable). One client reads the route: the `Project insights` panel. Removal therefore includes the panel.

## Existing Tool Considered

The alternatives check of 2026-12-25 in #11532 records verdict `none` and gives internal refactoring of existing code as the reason. The change adds no new code and no dependency; it deletes existing code, so no open tool or library covers the need and the build cost is zero.

Internal code the change deletes:

- `get_repo_insights` and `InsightsResponse` (`src/devops_cli/server/routes/roadmap_api.py:68`, `:279`), with the `InsightSummary` import and the `__all__` row `InsightsResponse`.
- `InsightSummary`, `RoadmapReader.list_insights` and `ValkeyReader.list_insights` (`src/devops_cli/server/roadmap_reader.py:94`, `:148`, `:390`), with the `public_insights_key` import and the `__all__` row `InsightSummary`.
- `public_insights_key` and the `RepoRef` import of its module (`src/devops_cli/roadmap/brain_weekly.py:28`, `:45`).
- `tests/server/test_roadmap_api_insights.py` in full, and the insights parts of the three test files named under Impact.
- The `Project insights` panel (id 119) and the `insight_repo` variable of `k8s/devops/dashboards/roadmap-pipeline.json`.
