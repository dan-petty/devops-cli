# roadmap-refine/waits Specification Delta

## ADDED Requirements

### Requirement: Post-release live proofs use Pending an agent after the release
`refine` and `resolve_answer` SHALL share one helper to route post-release live proofs and live reads to `Pending an agent after the release` (naming command, earliest start, and retention-based latest start) while keeping `Pending a person after the merge` for owner-only merge steps. `CONST_ROADMAP_REFINE_RULES_SINCE` MUST match `docs/roadmap/refine.md`.

#### Scenario: Live proof criterion vs merge criterion
- **WHEN** `validate_proposal` receives a post-release live-proof question or a merge question
- **THEN** the live-proof question adds `Pending an agent after the release` without `a person MUST complete`, and the merge question adds `Pending a person after the merge`

### Requirement: One-command items record next_step=agent
When `cannot_build` provides a non-empty `agent_command`, refine SHALL record `refine.next_step=agent`, `refine.agent_command`, and `refine.agent_latest_start` without setting `refine.cannot_build`.

#### Scenario: One-command agent item
- **WHEN** `plan_refine` receives a `cannot_build` reply with `agent_command`
- **THEN** refine records `refine.next_step=agent`, `refine.agent_command`, and `refine.agent_latest_start` without `refine.cannot_build`
