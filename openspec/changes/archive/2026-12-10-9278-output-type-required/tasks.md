# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the helper, the scan of `output_type=`, the scan of `create_model`, the `DecisionPoint` bound
  - Verification: `$ uv run pytest tests/ai/client/test_ai_client_reply_type.py tests/roadmap/test_roadmap_decision_point.py`
- [x] 1.2 Add `structured_output_type` and move the reply models to `StructuredReply`
  - Verification: `$ uv run pytest tests/ai/client/test_ai_client_structured.py`
- [x] 1.3 Bind `investigate`, the decision step and `DecisionPoint.output_type` to `StructuredReply`
  - Verification: `$ uv run mypy src`

## 2. Documents

- [x] 2.1 Update the spec `ai-structured-reply-constraint`
  - Verification: `$ uv run devops openspec validate --all --strict`
