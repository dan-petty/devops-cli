# Design

## Context

`chat_structured` hands the reply model to pydantic-ai as `NativeOutput(schema)` when the resolved
model profile reports `supports_json_schema_output`, else `PromptedOutput(schema)`
(src/devops_cli/ai/client/structured.py:106-114). pydantic-ai builds the schema of that model with
`TypeAdapter(model).json_schema(schema_generator=GenerateToolJsonSchema)`
(pydantic_ai/_output.py:1149 in 2.79.0), and Pydantic generates it in validation mode, where a field
that has a default is not in `required`. A model can therefore answer `{}` or a null object, and
`schema.model_validate_json` accepts it and fills the defaults.

The reply models live in 9 modules: `roadmap/stage/stage_verify.py`, `roadmap/split/split.py`,
`roadmap/intake/intake_model.py`, `roadmap/consolidate_judge.py`, `roadmap/steps/review_facts.py`,
`roadmap/refine/refine.py`, `ai/analyze/outlines.py`, `ai/research/models.py` and
`ai/agent_audit/grouping.py`. `RefineReply` is the one model that lists its keys by hand, through a
`json_schema_extra` lambda (refine.py:513, added by #9177). See proposal.md for the measurements.

The pinned `pydantic==2.14.4` gives the two `ConfigDict` options that change this, and
`pydantic-ai==2.79.0` keeps the `required` list of the model in the constraint it sends (see
proposal.md - Feasibility).

## Goals / Non-Goals

**Goals:**

- Every property of the JSON schema of every reply model of `chat_structured` appears in `required`.
- A reply model that a later change adds gets that behavior by deriving from one base.
- A schema of another base fails the type check at its call site, before the merge.
- The hand-written key list of `RefineReply` goes.

**Non-Goals:**

- No runtime rejection of a reply that omits a key: validation keeps filling the default, and
  `RefineReply._coerce_variant` and `_exactly_one_variant` keep their behavior.
- No change to which constraint a provider receives: the `NativeOutput` / `PromptedOutput` selection
  and the Claude-group `tool_choice` rule stay as they are.
- No change to a reply prompt or to the reply cache.

## Decisions

### 1. The two options live in one shared base

`StructuredReply(BaseModel)` in `src/devops_cli/ai/client/structured.py` sets
`json_schema_mode_override="serialization"` and `json_schema_serialization_defaults_required=True`.
Each reply model and each nested reply model derives from it. A nested model needs the base too,
because Pydantic applies `model_config` only to the model that sets it.

*Rejected:* the two options in the `model_config` of each reply model. That repeats the config in 35
classes, and a new reply model forgets it.

*Rejected:* a `json_schema_extra` lambda that writes the key list on each reply model. That repeats
a hand-written list per model. #9177 added one to `RefineReply` (refine.py:513) and left the other
11 models of the issue table with no required key.

### 2. Serialization mode, and a test that keeps the keys tied to the fields

`json_schema_mode_override="serialization"` is the mode in which
`json_schema_serialization_defaults_required` applies, and it keeps the aliases that a field
declares: `StateTransition.from_state` and `.to_state` still appear as `from` and `to`, which the
prompt `ai/tasks/mental_model_synthesis.md` and the stored mental-model YAML use. The mode also
lists a computed field or a serialization alias as a property, so
`test_every_structured_reply_key_is_required` compares the `properties` keys with the schema key of
each model field, that is `serialization_alias`, else `alias`, else the field name.

*Rejected:* set `serialization_alias` to the field name to make the comparison trivial. The schema
would ask the model for `from_state` and `to_state`, and the mental-model YAML and
`tests/ai/research/test_ai_research_mental_model.py` would change with it.

*Rejected:* remove the alias. The prompt and the stored mental-model files use `from` and `to`.

### 3. The schema bound is the base, at the client and at each protocol

`chat_structured`, `run_structured_output` and `_structured_output_type` take
`type[T]` with `T` bound to `StructuredReply`. `StageClient` (roadmap/stage/stage.py:957),
`StructuredClient` (roadmap/steps/review_judge.py:42), `JudgeClient`, `_call_structured` and the `_T` TypeVar
of `_call_judge_step` (roadmap/consolidate_judge.py:41, 232, 270, 364) carry the same bound.
`_call_judge_step` takes `schema_cls: type[_T]` and passes it to `_call_structured`, so a `_T`
bound to `BaseModel` makes mypy --strict report an incompatible type variable. Bind `_T` to
`StructuredReply`, and keep the `BaseModel` import in that module only for a class that still
needs it. With these bounds, the structural type of each fake and
of `LLMClient` still matches. `roadmap/stage/stage.py` and `roadmap/steps/review_judge.py` then
import no `BaseModel`.

*Rejected:* keep `BaseModel` and rely on the new test. The test collects the subclasses of
`StructuredReply`, so a new schema of plain `BaseModel` passes it.

*Rejected:* raise at runtime in `chat_structured` for a schema of another base. That stops a live
job instead of the pull request, and AGENTS.md rule 11 asks for a check that fails if the problem
returns.

### 4. The test imports each module whose text names the base

`test_every_structured_reply_key_is_required` walks `src/devops_cli/**/*.py`, imports each module
whose text names `StructuredReply`, and collects each subclass at each depth. A reply module that a
later change adds is covered as soon as it names the base, with no list to update. The two tests
beside it read the config of the base and assert that the collected names hold the 35 classes of the
issue table.

### 5. Validation keeps filling a missing key with its default

The two options change the JSON schema only. `model_validate` fills a missing key with its default,
so `RefineReply.model_validate({"cannot_build": ...})` and `Verification.model_validate({})` keep
their current behavior, and no reply that the Service stores becomes unreadable.

## Risks / Trade-offs

- [A reply schema grows, and `PromptedOutput` sends it in the prompt] → The 12 schemas of the issue
  table grow from 26,693 to 27,785 bytes of JSON (+4.1%), and the largest single growth is
  `RefineReply` (5,410 to 5,635 bytes). The reply prompt budget of each task holds.
- [Serialization mode lists a computed field or an excluded field as a property] → The key-vs-field
  comparison of the test fails on such a key. A probe of the 9 reply modules finds no computed field
  and no `Field(exclude=True)` in a reply model; `exclude=True` appears only in
  `roadmap/consolidate.py:288-290` and `core/fail_to_pass.py:107`.
- [A schema of another base reaches `chat_structured` from a module that names no
  `StructuredReply`] → The bound of `chat_structured` and of each protocol fails the type check at
  the call site, which `make lint` runs.
- [The `json_schema_extra` lambda of `RefineReply` and the base both write `required`] → The task
  deletes the lambda in the same change, and the requirement of `RefineReply` names the config.

## Migration Plan

No migration: the change ships in the next release of the Service. After that release, the review
agent measures the invalid-attempt ratio of each job over 7 days, as the tasks name it.

## Open Questions

None.
