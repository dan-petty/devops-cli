# Spec Delta

## MODIFIED Requirements

### Requirement: Each reply model and each nested reply model derives from the base
Each reply model of `chat_structured` and each model nested in a reply SHALL derive from `StructuredReply`, because Pydantic applies its JSON-schema configuration only to the model that sets it.

#### Scenario: The models that the reply modules define
- **WHEN** a test imports each module of `src/devops_cli` whose text names `StructuredReply` and collects each subclass of `StructuredReply` at each depth
- **THEN** the collected names hold each of `Verification`, `Finding`, `Locator`, `SplitPlan`, `SplitPart`, `ModelProposal`, `ModelEvidence`, `Judgement`, `Proposal`, `Rebuttal`, `Citation`, `MemberVerdict`, `ProposedMember`, `ReviewReply`, `ReplyEvidence`, `RefineReply`, `RefinementProposal`, `AcceptanceCriterion`, `CannotBuild`, `DeferredPart`, `DesignOption`, `QuestionAnswer`, `EnhancedMetadataOutput`, `SocraticInquiryResult`, `KnowledgeGap`, `ClarifyingQuestion`, `CodeLookupInstruction`, `MentalModel`, `StateTransition`, `CausalGraph`, `CausalNode`, `CausalEdge`, `InvariantRule`, `GroupingReply`, `GroupedSignatures`, `JudgeFinding`, `Refutation`, `AnswerReply`, `ProposedAnswer`, `AnswerSource`, `AlternativesReply`, `AdrConflict`, `ConflictResolution`, `ResolvedBlock` and `Statement`
