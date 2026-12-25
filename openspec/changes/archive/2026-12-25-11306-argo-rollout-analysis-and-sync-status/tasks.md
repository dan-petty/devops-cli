# Tasks

## 1. Remove the rollout analysis

Kind: deletion.

- [x] 1.1 Remove the command `rollouts_analyze`, the gate, its plan, its models, its table and its row in `CONST_MCP_EXPOSURE_TABLE`.
  - Verification: `$ ! git grep -n -E 'rollouts_analyze|evaluate_rollout_gate|RolloutMetricThreshold|RolloutAnalysisResult|rollout_analysis_table' -- src tests docs/commands docs/MCP_TOOLS.md`
- [x] 1.2 Remove the tests of the gate, with `tests/argo/test_rollouts.py`, and the snapshot of the MCP tool.
  - Verification: `$ uv run pytest -n 4 tests/argo tests/ai/mcp tests/commands/test_argo_dry_run.py tests/commands/test_cli_format_adoption.py tests/http/test_http_egress.py`

## 2. Documents

Kind: documents.

- [x] 2.1 Generate the command and MCP documents again.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
