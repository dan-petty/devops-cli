## ADDED Requirements

### Requirement: Triage reads one roadmap store
`devops gh issue triage` SHALL read the taxonomy audit and the open-issue counts from one roadmap store, because each store lists every issue of the repository.

#### Scenario: One store open
- **WHEN** `uv run pytest -q tests/commands/test_gh_cmd.py -k store_once` runs `devops gh issue triage` over the in-memory store
- **THEN** the command exits 0 and opens the store one time.

#### Scenario: Two calls next to each other
- **WHEN** an agent calls `gh_issue_view` on `/planning/mcp` of the released server, alone and then next to a `k8s_status` call
- **THEN** the call next to `k8s_status` takes less than 1.5 times the call alone.
