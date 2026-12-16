# Spec Delta

## ADDED Requirements

### Requirement: The Runner Image job averages under 360 s
The mean duration of 10 successful `Runner Image` job runs on pull requests SHALL be under 360 s.

#### Scenario: Ten successful pull request runs
- **WHEN** after the pull request merges, an agent reads the last 10 successful pull request runs of `image.yml` with `uv run devops gh api 'repos/dan-petty/devops-cli/actions/workflows/image.yml/runs?event=pull_request&status=success&per_page=10'` and reads the `Runner Image` job of each run with `uv run devops gh api 'repos/dan-petty/devops-cli/actions/runs/<run_id>/jobs?filter=latest&per_page=100'` no earlier than when 10 complete and no later than 90 days after the merge
- **THEN** the mean duration of the 10 `Runner Image` jobs is under 360 s
