# ai-structured-reply-constraint Specification

## Purpose
Which constraint each provider gets for a structured reply of `chat_structured`, in which form, and which provider keeps the schema in the system message only.

## Requirements

### Requirement: An agent with a tool output sends tool choice auto to a Claude group
An agent with a tool output and no text output SHALL send `tool_choice: "auto"` and its tool list to each accepted name of a Claude group of the gateway, that is a route whose last path segment starts with `claude-`, because the provider API refuses a forced tool choice for the model. It SHALL send `tool_choice: "required"` to every other model.

#### Scenario: The stage planner on a Claude group
- **WHEN** an agent with a tool output runs on `claude-sonnet-5-5` through the gateway
- **THEN** the request body has `tool_choice` `auto` and offers the tool `final_result`

#### Scenario: A provider-prefixed Claude name
- **WHEN** the same agent runs on `anthropic/claude-sonnet-5-5` through the gateway
- **THEN** the request body has `tool_choice` `auto` and offers the tool `final_result`

#### Scenario: A model that is not a Claude group
- **WHEN** the same agent runs on `devops-chat` through the gateway
- **THEN** the request body has `tool_choice` `required`

### Requirement: Structured output uses NativeOutput when the model profile supports JSON-schema output
When executing `chat_structured`, the client SHALL select `NativeOutput(schema)` whenever the resolved pydantic-ai model profile sets `supports_json_schema_output` to true and the provider is not `copilot` or `github_copilot`, delegating provider wire formatting (`response_format` or `output_config.format`) and output validation retries to `pydantic-ai`.

#### Scenario: A refinement proposal to a native JSON-schema model
- **WHEN** `chat_structured` asks an OpenAI, gateway, Ollama, or capable Claude model for a `RefinementProposal`
- **THEN** the agent uses `NativeOutput(RefinementProposal)` and the provider receives its native JSON-schema constraint without a manual schema block added by `chat_structured`.

### Requirement: Structured output uses PromptedOutput when native JSON-schema output is unavailable
When the resolved pydantic-ai model profile does not support JSON-schema output, or when the configured provider is `copilot` or `github_copilot`, `chat_structured` SHALL select `PromptedOutput(schema)` so `pydantic-ai` prompts for the schema without sending a native `response_format` or `output_config.format` constraint.

#### Scenario: A refinement proposal through Copilot or an unprofiled model
- **WHEN** `chat_structured` asks the `copilot` provider or a Claude model with `supports_json_schema_output` disabled for a `RefinementProposal`
- **THEN** the agent uses `PromptedOutput(RefinementProposal)` and sends no native JSON-schema `response_format` or `output_config.format`.

### Requirement: One shared base lists each reply field as required
The AI client SHALL define one `StructuredReply` base model in `src/devops_cli/ai/client/structured.py` whose `model_config` sets `json_schema_mode_override` to `serialization` and `json_schema_serialization_defaults_required` to true, so that Pydantic lists each field that has a default in the `required` list of the JSON schema.

#### Scenario: The configuration of the base
- **WHEN** a test reads `StructuredReply.model_config` and the base classes of `StructuredReply`
- **THEN** the config holds `json_schema_mode_override` `serialization` and `json_schema_serialization_defaults_required` true, and `StructuredReply` derives from `BaseModel`

### Requirement: Each reply model and each nested reply model derives from the base
Each reply model of `chat_structured` and each model nested in a reply SHALL derive from `StructuredReply`, because Pydantic applies its JSON-schema configuration only to the model that sets it.

#### Scenario: The models that the reply modules define
- **WHEN** a test imports each module of `src/devops_cli` whose text names `StructuredReply` and collects each subclass of `StructuredReply` at each depth
- **THEN** the collected names hold each of `Verification`, `Finding`, `Locator`, `SplitPlan`, `SplitPart`, `ModelProposal`, `ModelEvidence`, `Judgement`, `Proposal`, `Rebuttal`, `Citation`, `MemberVerdict`, `ProposedMember`, `ReviewReply`, `ReplyEvidence`, `RefineReply`, `RefinementProposal`, `AcceptanceCriterion`, `CannotBuild`, `DeferredPart`, `DesignOption`, `QuestionAnswer`, `EnhancedMetadataOutput`, `SocraticInquiryResult`, `KnowledgeGap`, `ClarifyingQuestion`, `CodeLookupInstruction`, `MentalModel`, `StateTransition`, `CausalGraph`, `CausalNode`, `CausalEdge`, `InvariantRule`, `GroupingReply`, `GroupedSignatures`, `JudgeFinding`, `Refutation`, `AnswerReply`, `ProposedAnswer`, `AnswerSource`, `AlternativesReply`, `AdrConflict`, `ConflictResolution`, `ResolvedConflictFile` and `Statement`

### Requirement: A reply model that an agent call sends with output_type derives from the base
Each reply model that an agent call sends with `output_type=`, and not through `chat_structured`, SHALL derive from `StructuredReply`, and `structured_output_type` SHALL refuse a type that does not.

#### Scenario: A plain model goes to the helper
- **WHEN** a test calls `structured_output_type` with a model that derives from `BaseModel` only, or with a `list` of one
- **THEN** the helper raises `ValidationTypeError`, and it gives back a `StructuredReply` class, or a `list` of one, as it got it

#### Scenario: A source file names a model directly
- **WHEN** a test parses each file of `src` and finds an `output_type=` argument that is not `str`, a typed `output_type` parameter or attribute, or a call of `structured_output_type`
- **THEN** the test fails and names the file and line, and a `create_model(...)` call with no `__base__` fails the same way

#### Scenario: A decision point gets a plain model
- **WHEN** `DecisionPoint` is built with an `output_type` that derives from `BaseModel` only
- **THEN** it raises `DevOpsValidationError` that names the model

### Requirement: Every schema key is required
The JSON schema of each `StructuredReply` subclass SHALL hold every property name of its top schema in that schema's `required` list, and every property name of each `$defs` entry that holds properties in that entry's `required` list.

#### Scenario: The schema of each reply model
- **WHEN** a test walks each subclass of `StructuredReply`, its top schema and each `$defs` entry of its schema
- **THEN** each property name of that schema appears in its `required` list, such as `findings` for `Verification` and `parts` for `SplitPlan`

### Requirement: Each schema key names a model field
The JSON schema of a `StructuredReply` subclass MUST hold one property for each model field, named by the field's `serialization_alias`, else its `alias`, else its field name, so that a computed field or a serialization alias adds no key that no field carries.

#### Scenario: The aliases of a state transition
- **WHEN** a test compares, for the top schema and for each `$defs` entry whose key is the name of a collected class, the `properties` keys with the schema key of each field of that class
- **THEN** the two key sets are equal, and the properties of `StateTransition` hold `from` and `to`

### Requirement: The client takes only a structured reply schema
`chat_structured`, `run_structured_output` and each client protocol that passes a reply schema SHALL accept only a `StructuredReply` subclass as its schema, so that the type check refuses a schema of another base at its call site.

#### Scenario: A schema of another base
- **WHEN** `uv run mypy src/devops_cli` checks a call of `chat_structured` whose schema derives from `BaseModel` alone
- **THEN** it reports an error, and it reports no error for the reply models that derive from `StructuredReply`

### Requirement: The refine reply lists both of its keys as required
`RefineReply` SHALL derive from `StructuredReply`, SHALL keep `extra` `forbid`, SHALL list `proposal` and `cannot_build` in `required` through the base, and SHALL set no `json_schema_extra`.

#### Scenario: The schema of the refine reply
- **WHEN** `uv run pytest tests/roadmap/refine/test_roadmap_refine_reply_schema.py -q` runs
- **THEN** the tests pass, `RefineReply.model_json_schema()["required"]` holds `proposal` and `cannot_build`, and `RefineReply.model_config` holds no `json_schema_extra`
