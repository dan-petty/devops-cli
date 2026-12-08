# roadmap-resolve Specification

## ADDED Requirements

### Requirement: Packaged gold score fallback
When `devops roadmap resolve` runs without `--plan`, `live_run_problem` SHALL check `gold_score_path()` in the data directory first and fall back to the packaged `src/devops_cli/roadmap/gold_score.json` when no data-directory file exists.

#### Scenario: Empty data directory with packaged score
- **WHEN** `devops roadmap resolve` runs without `--plan` with an empty data directory and the passing packaged `gold_score.json`
- **THEN** the gold-set gate passes and the run proceeds

#### Scenario: Missing or failing gold score
- **WHEN** `live_run_problem` finds no score at either path, or finds a packaged score with `51` matches of `58`
- **THEN** `live_run_problem` returns the gate failure message

### Requirement: Resolve limit setting and workflow template args
When `--limit` is omitted, `devops roadmap resolve` SHALL apply `roadmap.resolve.limit`, and `k8s/devops/workflowtemplate-roadmap-resolve.yaml` SHALL pass no `--limit` argument while `HELP.roadmap.resolve` and `HELP.roadmap.resolve_limit` name the packaged score and setting.

#### Scenario: Default limit from settings and template lint
- **WHEN** `roadmap.resolve.limit` is set to `2` with `--limit` omitted and a queue of 5 items, and `argo lint --offline k8s/devops/workflowtemplate-roadmap-resolve.yaml` runs
- **THEN** at most 2 items are selected and `argo lint --offline` exits 0
