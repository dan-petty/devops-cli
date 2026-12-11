# Design: #7958

## Context
`EngineGrade` already computes `infra_share = share(counts.infra, counts.all_attempts)`, and `select_stage_engine` routes `engine_share` percent of stage attempts to Kilo when `engine` stays at its default `coder`.

## Goals / Non-Goals
- **Goals**:
  - Render `texts.grades_column_infra` and `_ratio_text(entry.infra_share)` in `_engine_section` of `src/devops_cli/roadmap/job_grade_report.py`.
  - Set `roadmap.stage.engine_share: 50` in `k8s/devops/configmap.yaml` without setting `engine: kilo`.
- **Non-Goals**:
  - Recording the post-release 7-day trial decision or deleting/replacing an engine before 30 non-infra attempts per engine accumulate.

## Decisions
1. **Default engine stays `coder`**: Setting `engine: kilo` bypasses `engine_share` and sends 100% of attempts to Kilo; keeping `engine` unset (default `coder`) with `engine_share: 50` splits traffic 50/50 across both engines in the same window.
2. **Column placement**: Append `texts.grades_column_infra` and `_ratio_text(entry.infra_share)` at the end of `_engine_section`, matching the existing `_ratio_text` formatting used by the main grade table.

## Risks / Trade-offs
- **Live Kilo failures**: If Kilo fails on provider base URL or auto-approval after release, an agent files a bug with the `engine=kilo` result line and pauses the decision until fixed.
