# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for the read-before-lack prompt rule and reply validation in `tests/roadmap/test_roadmap_alternatives.py`
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py -k "lack or test_a_covering_tool_makes_one_comment_one_block_and_the_record or test_no_content_line_of_the_comment_is_in_the_block_of_the_same_check"`
- [x] 1.2 Implement the prompt rule, unverified-lacks message, and `validate_reply` / `_block_of` handling
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_alternatives_job_result.py tests/roadmap/test_roadmap_alternatives_project_facts.py`

## 2. Documents

- [x] 2.1 Verify documentation, OpenSpec validation, static checks, and `fail-to-pass`
  - Verification: `$ uv run devops docs check && uv run devops openspec check && uv run devops ci fail-to-pass --base origin/main`
