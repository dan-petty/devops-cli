## REMOVED Requirements

### Requirement: The Service asks Jev about the criteria of a green stage draft
**Reason**: The Jev completeness check is deleted because `stage_ready.completeness` was removed in PR #8280 and the pilot was a no-go (#8474).
**Migration**: None.

### Requirement: A doubt or an error of Jev only holds the draft
**Reason**: Removed with the Jev completeness check (#8474).
**Migration**: None.

### Requirement: The check skips what it cannot judge and counts its outcome
**Reason**: Removed with the Jev completeness check (#8474).
**Migration**: None.

### Requirement: Jev reads the diff of a stage draft from the compare of its base branch
**Reason**: Removed with the Jev completeness check (#8474).
**Migration**: None.

## ADDED Requirements

### Requirement: Green stage drafts are marked ready without completeness gating
The `watch` row SHALL mark green plan drafts ready through `draft_readiness` without invoking a Jev completeness check, `stage.jev`, `roadmap.stage.jev_completeness`, or `devops_cli_roadmap_jev_completeness_total`.

#### Scenario: Green stage draft requires no Jev completeness check
- **WHEN** the `watch` row evaluates a green plan draft that passes `draft_readiness`
- **THEN** the draft is marked ready without reading `RoadmapStageConfig.jev_completeness` or emitting `devops_cli_roadmap_jev_completeness_total`
