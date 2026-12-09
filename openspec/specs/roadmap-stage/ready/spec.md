# roadmap-stage/ready Specification

## Purpose
How the Service marks a green stage draft ready for review: the check for open findings and the read before the mark. No Jev check of the criteria runs.

## Requirements

### Requirement: Green stage drafts are marked ready without completeness gating
The `watch` row SHALL mark green plan drafts ready through `draft_readiness` without invoking a Jev completeness check, `stage.jev`, `roadmap.stage.jev_completeness`, or `devops_cli_roadmap_jev_completeness_total`.

#### Scenario: Green stage draft requires no Jev completeness check
- **WHEN** the `watch` row evaluates a green plan draft that passes `draft_readiness`
- **THEN** the draft is marked ready without reading `RoadmapStageConfig.jev_completeness` or emitting `devops_cli_roadmap_jev_completeness_total`
