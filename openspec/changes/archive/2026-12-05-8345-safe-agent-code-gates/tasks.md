# Tasks

## 1. Behavior

- [x] 1.1 Write failing test for G1 claim rules and G2 duplicate close limits
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_claim.py tests/roadmap/test_roadmap_claim_command.py tests/commands/test_gh_issues_close.py tests/core/test_passthrough.py tests/roadmap/intake/test_roadmap_intake_duplicates.py`
- [x] 1.2 Implement Part A (`claim.py`, `store.py`, `github_store.py`, `RoadmapFake`, `GitHubFake`) and Part B (`passthrough.py`, `commands/gh.py`, `github/issues.py`, `intake.py`)
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/roadmap/test_roadmap_claim.py tests/roadmap/test_roadmap_claim_command.py tests/commands/test_gh_issues_close.py tests/core/test_passthrough.py tests/roadmap/intake/test_roadmap_intake_duplicates.py`

## 2. Documents and Records

- [x] 2.1 Post Part C G3 comments on #8227 and #7497
  - Verification: `$ unset VIRTUAL_ENV && uv run devops gh issue view 8227 --comments && uv run devops gh issue view 7497 --comments`
- [x] 2.2 Add ADR 0052 and update `SECURITY.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/commands/gh.md`, `docs/adr/README.md`, `docs/MCP_TOOLS.md`, and `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py tests/invariants/test_living_specs.py && uv run devops docs check`
