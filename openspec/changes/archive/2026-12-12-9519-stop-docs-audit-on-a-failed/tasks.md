# Tasks: #9519

## 1. Failed check tools (behavior)

- [x] 1.1 Add the failing tests: each failure of a check tool raises `ToolExecutionError`, the Vale error on stderr as indented JSON gives its `Text` in the message, and a `docs check` defect line of another kind gives a `docs-check` finding of its page.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`
- [x] 1.2 Parse each tool output with `_tool_json`, raise for a failed `docs check`, `docs generate` or drift probe, give a finding for each defect line of `docs check`, keep the end of the output on one line in the error, and delete the fallback finding of `_check_stale_docs`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py tests/commands/test_roadmap_step_docs_audit.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
