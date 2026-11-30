# roadmap-plan-check Specification Delta

## MODIFIED Requirements

### Requirement: The plan-check job waits for the title job
The `plan-check` job of `.github/workflows/pr-checks.yml` SHALL list `semantic-title` in `needs` and SHALL use `!cancelled()` in its condition, with no `always()`.

#### Scenario: The workflow condition
- **WHEN** the check `Semantic PR title` fails on a plan pull request of the Service
- **THEN** the job `Plan Check` of the same run starts after it, as a live run shows, and `uv run devops ci --check --only actionlint,zizmor` passes
