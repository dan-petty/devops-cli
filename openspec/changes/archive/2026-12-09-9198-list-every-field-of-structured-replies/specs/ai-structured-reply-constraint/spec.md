# ai-structured-reply-constraint Specification (delta)

## ADDED Requirements

### Requirement: One shared base lists each reply field as required
The AI client SHALL define one `StructuredReply` base model in `src/devops_cli/ai/client/structured.py` whose `model_config` sets `json_schema_mode_override` to `serialization` and `json_schema_serialization_defaults_required` to true, so that Pydantic lists each field that has a default in the `required` list of the JSON schema.

#### Scenario: The configuration of the base
- **WHEN** a test reads `StructuredReply.model_config` and the base classes of `StructuredReply`
- **THEN** the config holds `json_schema_mode_override` `serialization` and `json_schema_serialization_defaults_required` true, and `StructuredReply` derives from `BaseModel`

### Requirement: Each reply model and each nested reply model derives from the base
Each reply model of `chat_structured` and each model nested in a reply SHALL derive from `StructuredReply`, because Pydantic applies its JSON-schema configuration only to the model that sets it.

#### Scenario: The models that the reply modules define
- **WHEN** a test imports each module of `src/devops_cli` whose text names `StructuredReply` and collects each subclass of `StructuredReply` at each depth
- **THEN** the collected names hold each of `Verification`, `Finding`, `Locator`, `SplitPlan`, `SplitPart`, `ModelProposal`, `ModelEvidence`, `Judgement`, `Proposal`, `Rebuttal`, `Citation`, `MemberVerdict`, `ProposedMember`, `ReviewReply`, `ReplyEvidence`, `RefineReply`, `RefinementProposal`, `AcceptanceCriterion`, `CannotBuild`, `DeferredPart`, `DesignOption`, `QuestionAnswer`, `EnhancedMetadataOutput`, `SocraticInquiryResult`, `KnowledgeGap`, `ClarifyingQuestion`, `CodeLookupInstruction`, `MentalModel`, `StateTransition`, `CausalGraph`, `CausalNode`, `CausalEdge`, `InvariantRule`, `GroupingReply` and `GroupedSignatures`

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
