# Proposal: warning alert RoadmapServiceToolUnused (#10048)

## Why

`RoadmapServiceToolUnused` computes the calls of a tool for each `row` (`k8s/devops/monitoring/prometheus-rules-values.yaml`). The rows share a toolset, and one row can have no use for one of its tools. On live Prometheus, 2026-12-16, 7 days:

- `write_file` of the toolset `coder`: the row `stage` called it 466 times and `implement` 87 times. The row `fix_checks` called it 0 times, because it edits files that exist. The alert fired for that row, and no list in the source removes a Coder tool for one row.
- `read_comment` of the toolset `alternatives`: the alternatives check offers it only when the request lists older comments by index (#9225, live 2026-12-10 02:42 UTC). The last sample of its series is 2026-12-10T02:41:37Z: no run offered it after that release. The alert is the rest of the old series, and it ends 7 days after that sample.

The rule also reads 4 jobs only. The alternatives row now runs in Jobs with `job="roadmap-alternatives"`, so the rule does not read their calls. With a sum over the rows, a call of a Job that the rule does not read would leave a tool that looks unused.

## What Changes

- `RoadmapServiceToolUnused` sums the calls and the runs over `row`: it fires by `tool` and `toolset`.
- Its selectors match `roadmap-service` and each `roadmap-` Job, as the selectors of `RoadmapToolErrorsRise` do.
- The description names no row.
- The dashboard keeps the calls of each row. No tool changes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the unused-tool alert fires for a tool that no row called, and reads each roadmap Job.
- `roadmap-stage/job`: the requirement on the series of the stage Jobs names the new matcher of `RoadmapServiceToolUnused`.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the rule and its comment.
- `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`.
- `docs/CLUSTER.md` and `k8s/README.md`.
- No change under `src/`, no dependency and no new series.

## Existing Tool Considered

The alert is one PromQL rule of the project, tested with `promtool` and checked with `pint`, which the repository already uses. No other tool covers the need. The change builds no code: about 4,000 tokens to write and keep.
