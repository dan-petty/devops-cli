# Proposal

## Why

Some agent calls send a reply model to a provider with `output_type=` and do not use `chat_structured`. #9198 gave `chat_structured` the base `StructuredReply`, which lists each field with a default in the `required` list of the schema. These calls kept a plain `BaseModel`, so a model could answer `{}` and validation filled the defaults. No check and no type bound covered them (#9262 found the sites).

The premise check of this change found two faults in the plan of the issue:

- `StructuredReply` does not remove defaults. Its config lists each defaulted field as required in the schema, and validation keeps the default. So the change moves each model to the base and keeps its defaults. A removed default would break calls such as `ConflictResolution(resolved=False, reason=...)`.
- `Refutation` in `consolidate_judge.py` is a `StrEnum`, not a reply model, so it stays as it is. The `Refutation` model is in `resolve_answer.py`.

## What Changes

1. `structured_output_type` (`src/devops_cli/ai/client/structured.py`) takes a `StructuredReply` class, or `list` of one, and returns it. Any other type raises `ValidationTypeError`. Its type bound makes mypy refuse a plain model at the call.
2. These models derive from `StructuredReply`: `JudgeFinding`, `Refutation`, `AnswerReply`, `ProposedAnswer`, `AnswerSource`, `AlternativesReply`, `AdrConflict`, `ConflictResolution`, `ResolvedConflictFile` and `Statement`. Each `create_model(...)` call in `src` names `__base__=StructuredReply`.
3. Each `output_type=` argument in `src` that names a model is a call of `structured_output_type`. `investigate` and `DecisionPoint.output_type` take only a `StructuredReply` class, and `DecisionPoint` raises `DevOpsValidationError` for a plain model.
4. Two tests hold the rule: a scan of `src` that fails on a direct `output_type=` model, and a scan that fails on a `create_model(...)` call with no base.

## Capabilities

### Modified Capabilities

- `ai-structured-reply-constraint`: each reply model that an agent call sends with `output_type=` derives from the base. The change adds one requirement and extends the list of reply models.

## Impact

The schema that the provider gets now lists each key of the models above as required. A reply that omits a key with a default still validates, so a caller sees no change. A provider that follows the schema now writes each key.

## Feasibility

Confirmed with `git grep output_type=` over `src`, a read of each model, `uv run mypy src` and the tests listed in `tasks.md`. All sites of `build_agent(...)` and `Agent(...)` pass through the helper or a typed pass-through.

## Existing Tool Considered

The alternatives check of the issue gives `none`. pydantic-ai builds the schema from the model, has no setting that lists a defaulted field as required and has no bound on the model class. The change reuses `StructuredReply` of #9198 and adds about 20 lines.
