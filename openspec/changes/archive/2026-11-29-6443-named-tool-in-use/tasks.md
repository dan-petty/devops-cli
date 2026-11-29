# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests for named-tool `in-use` verdicts, `tool_name` recording, prompt rule, and `covers_question` skip
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py tests/roadmap/refine/test_roadmap_refine_covers_check.py`
- [x] 1.2 Add `item_names_tool`, `AlternativesRecordKey.TOOL_NAME`, and `covers_question` integration
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main`

## 2. Documents

- [x] 2.1 Validate specs and checks
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,openspec`
