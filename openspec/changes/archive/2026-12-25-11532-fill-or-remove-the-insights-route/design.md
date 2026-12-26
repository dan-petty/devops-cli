# Design

## Context

See proposal.md — Why. The current state that shapes the plan, measured in this checkout on `origin/main` at `b86365865`:

- `git grep -n publish_public_insights origin/main -- src tests docs k8s` prints no line. The writer left the tree with the archived change `openspec/changes/archive/2026-12-25-11313-connect-or-remove-settings-with-no`.
- `git grep -n brain-insight-public origin/main -- src tests docs k8s` prints `src/devops_cli/roadmap/brain_weekly.py:51` and `tests/server/test_roadmap_api_insights.py:72`. No line of `src/` writes the key.
- `git grep -n list_insights origin/main -- src` prints `src/devops_cli/server/roadmap_reader.py:148`, `:390` and `src/devops_cli/server/routes/roadmap_api.py:288`. The route is `roadmap_api.py:279`.
- `git grep -n insight_repo origin/main -- src tests docs k8s` prints `k8s/devops/dashboards/roadmap-pipeline.json:2296` and `:2455` and `tests/grafana/test_grafana_dashboards.py:545`. The panel `Project insights` (id 119) and its variable `insight_repo` are the only client of the route in this repository.
- The lane of `src/devops_cli/roadmap/brain_weekly.py` is unchanged: its docstring at `:5` states that mode `on` writes `roadmap:v1:brain-entries:<owner>/<name>` and never the legacy insights key (ADR 0072).

## Goals / Non-Goals

Goals:

- The roadmap Service serves no insights route, and no symbol of the reader, the route model or the key helper survives.
- The OpenAPI snapshot and the roadmap pipeline dashboard hold no reference to the route.
- The specs that name the route, the panel or a dashboard count match the merged tree.

Non-Goals:

- A new projection of brain entries through the read API. No open item asks for one, and ADR 0072 makes `roadmap:v1:brain-entries:<owner>/<name>` the durable store.
- A change to `valkey-roadmap` ACLs. The selector `~roadmap:v1:brain-*` stays for the durable entries. No code uses the selectors `~roadmap:v1:brain-insight*` now, and a separate change can remove them. This change writes nothing to Valkey.

## Decisions

### Delete the route with its model, reader method and key helper

`InsightsResponse` (`src/devops_cli/server/routes/roadmap_api.py:68`) and `get_repo_insights` (`:279`) go, with `InsightSummary` (`src/devops_cli/server/roadmap_reader.py:94`), `RoadmapReader.list_insights` (`:148`), `ValkeyReader.list_insights` (`:390`), the `public_insights_key` import (`:31`) and `public_insights_key` itself (`src/devops_cli/roadmap/brain_weekly.py:45`). Its only reader was `roadmap_reader.py:394`, so the helper has no caller after the change. The import of `RepoRef` at `brain_weekly.py:28` goes with it: `:51` is its only use in that module, and Ruff `F401` would report the import left behind.

### Delete the dashboard panel and its variable with the route

The `Project insights` panel reads `/api/v1/roadmap/repos/${insight_repo}/insights?limit=20` (`k8s/devops/dashboards/roadmap-pipeline.json:2296`) with `root_selector` `insights` (`:2300`). After the route goes, the panel has no response to show. The `insight_repo` variable (`:2455`) has no other reader: `git grep -n insight_repo origin/main -- k8s` prints only `:2296`, `:2455` and the test line. `tests/grafana/test_grafana_dashboards.py:545` requires `("roadmap-pipeline.json", "insight_repo")` in the set of repository variables, so that assertion changes to the `repo` variable alone. The `infinity` datasource stays: `k8s/devops/dashboards/roadmap-service-telemetry.json` still reads the runs and claims routes with it (`:4090`, `:4220`).

### Update the dashboard counts of `grafana-dashboard-lint`

The requirement `Each counter panel states its empty case` names a `noValue` count for each of the seven dashboards, and the scenario of `The seven dashboards pass every empty-case rule` quotes the lint summary. Both were measured in this checkout:

- `grep -c '"noValue"' k8s/devops/dashboards/*.json` printed `ai-spend.json:19`, `devops-ai-rag.json:12`, `devops-cli.json:17`, `project-brain.json:21`, `project-metrics.json:18`, `roadmap-pipeline.json:26` and `roadmap-service-telemetry.json:50`.
- `uv run devops grafana dashboards lint k8s/devops/dashboards` printed `Linted 7 dashboard(s), 197 panel(s): 0 error(s), 0 warning(s).`
- On a copy of `k8s/devops/dashboards/` with the `Project insights` panel and the `insight_repo` variable removed, the same commands printed `roadmap-pipeline.json:25` and `Linted 7 dashboard(s), 196 panel(s): 0 error(s), 0 warning(s).`

The delta therefore writes the count of `roadmap-pipeline.json` as 25 and the panel total as 196, and sets the other five `noValue` counts to the values that the command printed, because a requirement that is rewritten under MODIFIED must read true in the merged tree.

### Update the OpenAPI snapshot by removing the entries

`docs/roadmap/service-api.openapi.json` is the hand-committed twin of the served document: `tests/server/test_roadmap_api.py:332` reads it and `:333` asserts `doc == committed`, where `doc` is `client.get("/api/v1/roadmap/openapi.json").json()`. No command generates the file (`git grep -n service-api origin/main -- src Makefile .pre-commit-config.yaml` prints no line). The change removes the path `/api/v1/roadmap/repos/{owner}/{name}/insights` and the schemas `InsightSummary` and `InsightsResponse` from the file, and the snapshot test proves that the file still equals the served document. FastAPI emits only the routes that the router registers, so the path and the two schemas are the whole difference.

## Rejected alternatives

- **Wire `brain_weekly` to write the public insights hash.** Rejected because the writer it would call is already gone (`git grep -n publish_public_insights origin/main -- src` prints no line), and `src/devops_cli/roadmap/brain_weekly.py:5` states that the weekly run writes `roadmap:v1:brain-entries:<owner>/<name>` and never a legacy insights key (ADR 0072). Wiring it needs a new projection design and an ADR change, which is a larger item than this bug.
- **Keep the route and answer 404 by hand.** Rejected because a hand-made 404 keeps a model, a reader method, a key helper, an OpenAPI entry and a panel for behavior that returns no data; the Service is pre-1.0 and carries no compatibility shim (CONTRIBUTING.md, "Pre-1.0 Alpha Status").
- **Keep `public_insights_key` for a later writer.** Rejected because after `roadmap_reader.py:394` goes, `git grep -n public_insights_key origin/main -- src tests` would match only its own definition; a helper with no caller hides the missing job again.
- **Keep the dashboard panel and let it show an empty table.** Rejected because the panel queries `/api/v1/roadmap/repos/${insight_repo}/insights?limit=20` (`k8s/devops/dashboards/roadmap-pipeline.json:2296`), which answers 404 after the route goes, and `noValue` applies to an empty result, not to an HTTP error.

## Risks / Trade-offs

- [A Grafana user has a saved link to the `Project insights` panel] → The panel leaves the dashboard in the same pull request; no open item asks for the data, and ADR 0029 keeps the read API cluster-private.
- [A route is removed from a cluster-private API] → No client in this repository reads it after the change (`git grep` census in tasks.md), and the dashboard panel that read it leaves in the same change.

## Migration Plan

No data migration. The roadmap Service image takes the new build and stops serving the path; the dashboard ConfigMap `grafana-devops-cli-roadmap-pipeline` applies with the panel gone. The hash `roadmap:v1:brain-insight-public:<owner>/<name>` holds no data (`git grep -n brain-insight-public origin/main -- src` prints only the key helper), so no cleanup write is needed. Rollback is a revert of the single pull request.

## Open Questions

- The host and the token of the `infinity` datasource live in the homelab Grafana configuration, outside this checkout. The panel description at `k8s/devops/dashboards/roadmap-pipeline.json:2269` states that the datasource holds only the host and the token, so this repository holds every reference to the route. A check of the homelab datasource configuration can confirm that it holds no other query to the route; it changes none of the tasks.
