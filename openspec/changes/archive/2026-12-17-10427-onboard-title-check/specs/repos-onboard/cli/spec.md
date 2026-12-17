## ADDED Requirements

### Requirement: Row 9 writes no required check of a removed workflow
When row 9 adds `github/repository.yaml`, the file SHALL hold no required check whose each rendered
workflow a commit removed from the default branch. When the removal leaves no required check, row 9
and row 10 SHALL write no required checks rule.

#### Scenario: The repository removed the title workflow
- **WHEN** the default branch lacks `github/repository.yaml`, and a merged commit removed
  `.github/workflows/pr-title.yml`
- **THEN** the settings file on the template branch requires no `PR title / Semantic PR title`
