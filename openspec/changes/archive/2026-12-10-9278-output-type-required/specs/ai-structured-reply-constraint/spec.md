# ai-structured-reply-constraint Specification (delta)

## ADDED Requirements

### Requirement: A reply model that an agent call sends with output_type derives from the base
Each reply model that an agent call sends with `output_type=`, and not through `chat_structured`, SHALL derive from `StructuredReply`, and `structured_output_type` SHALL refuse a type that does not.

#### Scenario: A plain model goes to the helper
- **WHEN** a test calls `structured_output_type` with a model that derives from `BaseModel` only, or with a `list` of one
- **THEN** the helper raises `ValidationTypeError`, and it gives back a `StructuredReply` class, or a `list` of one, as it got it

#### Scenario: A source file names a model directly
- **WHEN** a test parses each file of `src` and finds an `output_type=` argument that is not `str`, a bare name or attribute `output_type`, or a call of `structured_output_type`
- **THEN** the test fails and names the file and line, and a `create_model(...)` call with no `__base__` fails the same way

#### Scenario: A decision point gets a plain model
- **WHEN** `DecisionPoint` is built with an `output_type` that derives from `BaseModel` only
- **THEN** it raises `DevOpsValidationError` that names the model

## MODIFIED Requirements

### Requirement: Each reply model and each nested reply model derives from the base
Each reply model of `chat_structured` and each model nested in a reply SHALL derive from `StructuredReply`, because Pydantic applies its JSON-schema configuration only to the model that sets it.

#### Scenario: The models that the reply modules define
- **WHEN** a test imports each module of `src/devops_cli` whose text names `StructuredReply` and collects each subclass of `StructuredReply` at each depth
- **THEN** the collected names hold each of `Verification`, `Finding`, `Locator`, `SplitPlan`, `SplitPart`, `ModelProposal`, `ModelEvidence`, `Judgement`, `Proposal`, `Rebuttal`, `Citation`, `MemberVerdict`, `ProposedMember`, `ReviewReply`, `ReplyEvidence`, `RefineReply`, `RefinementProposal`, `AcceptanceCriterion`, `CannotBuild`, `DeferredPart`, `DesignOption`, `QuestionAnswer`, `EnhancedMetadataOutput`, `SocraticInquiryResult`, `KnowledgeGap`, `ClarifyingQuestion`, `CodeLookupInstruction`, `MentalModel`, `StateTransition`, `CausalGraph`, `CausalNode`, `CausalEdge`, `InvariantRule`, `GroupingReply`, `GroupedSignatures`, `JudgeFinding`, `Refutation`, `AnswerReply`, `ProposedAnswer`, `AnswerSource`, `AlternativesReply`, `AdrConflict`, `ConflictResolution`, `ResolvedConflictFile` and `Statement`
