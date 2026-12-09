# Proposal: #9198

## Why

`chat_structured` sends the schema of its reply model to the provider, and Pydantic keeps each
field that has a default out of the `required` list of that schema. A model can then answer `{}` or
a null object, and validation fills the missing keys with their defaults and accepts the reply. The
stage job read such a reply as a `Verification` with no finding, that is as a plan with no defect,
with no error (#9198). The issue body measures the effect on the Service:
`devops_cli_ai_structured_attempts_total{job="roadmap-service"}` held 41 invalid of 1,759 attempts
(2.3%) in the 6 days to 2026-12-08 06:00Z, and 173 invalid of 374 (46%) in the 31 hours to
2026-12-09 13:00Z, with 79 ERROR spans of 305 on `ai.client.chat_structured`. #9177 hand-listed the
two `RefineReply` keys as required (refine.py:511-514), and the invalid attempts fell to 0 in the 4
hours after it. That list covers one reply model of 12 and nothing stops the next schema.

## What Changes

- Add one shared base model, `StructuredReply`, in `src/devops_cli/ai/client/structured.py`. Its
  `model_config` sets `json_schema_mode_override="serialization"` and
  `json_schema_serialization_defaults_required=True`, so Pydantic lists each field that has a
  default in the `required` list of the schema. Validation still fills a missing key with its
  default, so a reply that omits a key stays acceptable to the model.
- Derive each reply model of the issue table, and each model nested in a reply, from that base: 35
  classes in 9 modules. A nested model needs the base too, because Pydantic applies the setting
  only to the model that sets it.
- Narrow the schema type bound of `chat_structured`, `run_structured_output` and
  `_structured_output_type` from `BaseModel` to `StructuredReply`, and the bound of the protocols
  that pass a reply schema, `StageClient` (stage.py:957), `StructuredClient`
  (review_judge.py:42), `JudgeClient`, `_call_structured` and the `_T` TypeVar of `_call_judge_step`
  (consolidate_judge.py:41, 232, 270, 364). mypy
  then refuses a schema of another base at each call site.
- Delete the `json_schema_extra` lambda of `RefineReply` (refine.py:513) and the module-level
  `T = TypeVar("T", bound=BaseModel)` of structured.py:52: the base replaces both.
- Add the test `test_every_structured_reply_key_is_required` to
  `tests/ai/client/test_ai_client_structured.py`, with `test_structured_reply_base_config` and
  `test_every_structured_reply_model_derives_from_the_base` beside it. That test imports each
  module of `src/devops_cli` whose text names `StructuredReply`, walks each subclass at each depth
  and checks each property name of the top schema and of each `$defs` entry against `required`, and
  checks the same names against the `model_fields` of the class.
- Update item 6 of `src/devops_cli/ai/knowledge_base/devops_cli/libraries/pydantic_ai.md` with the
  base and the required list.

A reply schema is the constraint that a service sends to its model, so this change carries a spec
delta: it changes what the provider receives, and it changes which schema a call site may pass.

## Capabilities

### Modified Capabilities

- `ai-structured-reply-constraint`: add the requirements that each structured reply model derives
  from one `StructuredReply` base, that each property of its schema appears in `required`, that each
  schema key matches a model field, that the client takes only a `StructuredReply` subclass as a
  schema, and that `RefineReply` keeps `proposal` and `cannot_build` required through the base with
  no `json_schema_extra`.

## Impact

- `src/devops_cli/ai/client/structured.py`: the base, the bounds, the removed `TypeVar`.
- The reply models of 9 modules: `roadmap/stage/stage_verify.py`, `roadmap/split/split.py`,
  `roadmap/intake/intake_model.py`, `roadmap/consolidate_judge.py`, `roadmap/steps/review_facts.py`,
  `roadmap/refine/refine.py`, `ai/analyze/outlines.py`, `ai/research/models.py`,
  `ai/agent_audit/grouping.py`.
- The three protocols above, plus `tests/ai/client/test_ai_client_structured.py`.
- No dependency changes: the project already pins `pydantic==2.14.4` (pyproject.toml:15).

## Fits One Pull Request

The change fits one pull request: one base class, 35 class headers in 9 modules, 3 protocols, 3
tests and one knowledge-base paragraph.

## Feasibility

Confirmed against the pinned libraries, `pydantic==2.14.4` and `pydantic-ai==2.79.0`
(pyproject.toml:15, 42), by a probe of `model_json_schema()` at the merge base of this branch:

- The 12 reply models of the issue table hold 28 schema entries that list a property outside
  `required`: 10 top-level schemas and 18 `$defs` entries. `Verification`, `SplitPlan`,
  `EnhancedMetadataOutput`, `SocraticInquiryResult` and `MentalModel` miss every key that has a
  default; only `GroupingReply` lists all of its keys.
- The same probe over the same 12 models with each of the 35 reply classes under a
  `StructuredReply` parent finds 0 such entries. `Verification.model_json_schema()["required"]`
  becomes `["findings"]`, and `MentalModel` requires all 8 of its keys and all 4 keys of
  `StateTransition`.
- `StateTransition` keeps the keys `from` and `to` that its fields declare as aliases, and each
  property name equals the field's `serialization_alias`, else its `alias`, else its field name, for
  all 12 models.
- `TypeAdapter(model).json_schema(schema_generator=GenerateToolJsonSchema)`, the call that
  `pydantic_ai._output._type_json_schema` makes (pydantic-ai 2.79.0), holds the same `required`
  lists, so the constraint that the provider receives lists every key.
- With the bounds of the change in place, `uv run mypy src/devops_cli` reports no error, and
  `uv run pytest tests/ai/client -q -n 4` passes 587 tests. `tests/ai/research`,
  `tests/ai/agent_audit`, `tests/roadmap/stage`, `tests/roadmap/split`, `tests/roadmap/refine`,
  `tests/roadmap/intake` and `tests/roadmap/steps` pass 2,250 tests. The two modules whose protocol
  is narrowed, `roadmap/stage/stage.py` and `roadmap/steps/review_judge.py`, then import no
  `BaseModel`.

## Existing Tool Considered

Pydantic covers the need. `ConfigDict` holds the two options
`json_schema_serialization_defaults_required` and `json_schema_mode_override`, and the project
already pins Pydantic 2.14.4 (pyproject.toml:15). The alternatives check of 2026-12-09 in the issue
body records the verdict `covers`, with no lack. One shared base class carries the two options to
each reply model, and the change builds no schema code of its own. The change deletes the internal
code that #9177 added for one model: the `json_schema_extra` lambda of `RefineReply`
(refine.py:513) and the hand-written key list inside it, plus the module-level
`T = TypeVar("T", bound=BaseModel)` of structured.py:52. Pydantic alone does not make a nested reply
model required, because a model applies its config only to itself, so the change also makes each
nested reply model derive from the base.
