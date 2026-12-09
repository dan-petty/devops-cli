# Tasks

## 1. List every field of a structured reply schema as required

Kind: behavior. Changes: `tests/ai/client/test_ai_client_structured.py`,
`src/devops_cli/ai/client/structured.py`, `src/devops_cli/roadmap/stage/stage_verify.py`,
`src/devops_cli/roadmap/split/split.py`, `src/devops_cli/roadmap/intake/intake_model.py`,
`src/devops_cli/roadmap/consolidate_judge.py`, `src/devops_cli/roadmap/steps/review_facts.py`,
`src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/ai/analyze/outlines.py`,
`src/devops_cli/ai/research/models.py`, `src/devops_cli/ai/agent_audit/grouping.py`,
`src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/steps/review_judge.py`.

- [ ] 1.1 Write the failing tests in `tests/ai/client/test_ai_client_structured.py`: `test_structured_reply_base_config` reads `StructuredReply.model_config` and its base classes; `test_every_structured_reply_model_derives_from_the_base` walks `src/devops_cli/**/*.py`, imports each module whose text names `StructuredReply`, collects each subclass of `StructuredReply` at each depth and asserts that the collected names hold the 35 classes that the spec scenario `The models that the reply modules define` lists; `test_every_structured_reply_key_is_required` asserts, for each collected class, that each `properties` key of the top schema and of each `$defs` entry appears in `required`, and that the `properties` keys equal the schema key of each field, that is `serialization_alias`, else `alias`, else the field name.
  Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_structured.py -k "structured_reply"`

- [ ] 1.2 Add `StructuredReply(BaseModel)` to `src/devops_cli/ai/client/structured.py` with the two `ConfigDict` options of decision 1 of design.md, and delete the module-level `T = TypeVar("T", bound=BaseModel)` and the `TypeVar` import.
  Verification: `$ uv run pytest -n 4 tests/ai/client/test_ai_client_structured.py -k "structured_reply_base_config"`

- [ ] 1.3 Derive the 35 reply classes of the 9 modules that the `## Context` section of design.md names from `StructuredReply`, import the base in each module, and narrow the bound of `_structured_output_type`, `run_structured_output` and `chat_structured` (`ai/client/structured.py`), of `StageClient` (`roadmap/stage/stage.py`), of `StructuredClient` (`roadmap/steps/review_judge.py`) and of `JudgeClient`, `_call_structured` and the `_T` TypeVar of `_call_judge_step` (`roadmap/consolidate_judge.py`) from `BaseModel` to `StructuredReply`, with the `BaseModel` import removed from `roadmap/stage/stage.py` and `roadmap/steps/review_judge.py`.
  Verification: `$ uv run mypy src/devops_cli && uv run pytest -n 4 tests/ai/client tests/roadmap/stage tests/roadmap/split tests/roadmap/refine tests/roadmap/intake tests/roadmap/steps -q`

- [ ] 1.4 Delete the `json_schema_extra` lambda of `RefineReply` (`src/devops_cli/roadmap/refine/refine.py:513`) and the paragraph of its docstring that explains the hand-written key list, and leave `extra="forbid"`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_reply_schema.py -q`

- [ ] 1.5 Run the reply suites of the two AI packages that hold a reply model and the type check over the whole tree.
  Verification: `$ uv run pytest -n 4 tests/ai/client tests/ai/research tests/ai/agent_audit tests/roadmap/stage tests/roadmap/split tests/roadmap/refine tests/roadmap/intake tests/roadmap/steps -q && uv run mypy src/devops_cli`

## 2. The knowledge base names the base and the required list

Kind: documents. Changes: `src/devops_cli/ai/knowledge_base/devops_cli/libraries/pydantic_ai.md`.

- [ ] 2.1 Item 6 of the page names `StructuredReply`, the two `ConfigDict` options, and the rule that each reply model and each nested reply model derives from it.
  Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: 7 days after the release, `uv run devops prometheus query 'sum by (job)(increase(devops_cli_ai_structured_attempts_total{outcome="invalid"}[7d])) / sum by (job)(increase(devops_cli_ai_structured_attempts_total[7d]))' --format json` prints a ratio below 0.05 for each job that holds at least one attempt, and the probe `uv run devops prometheus query 'prometheus_tsdb_lowest_timestamp_seconds' --format json` prints a timestamp at or before the start of that 7-day window. The review agent posts the two results in one comment on the item. On 2026-12-09 the ratio of `roadmap-service` was 0.46 over 31 hours.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
